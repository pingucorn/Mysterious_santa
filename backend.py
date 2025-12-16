from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import serialization, hashes


APP_NAME = "MysteriousSanta"
MAX_EXCLUSIONS_PER_PERSON = 1



# =========================
# Paths / Config
# =========================
def _sys_platform() -> str:
    import sys
    return sys.platform


def get_app_config_dir(app_name: str = APP_NAME) -> Path:
    """OS-appropriate config dir."""
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / app_name
        return Path.home() / "AppData" / "Roaming" / app_name

    if _sys_platform() == "darwin":
        return Path.home() / "Library" / "Application Support" / app_name

    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / app_name
    return Path.home() / ".config" / app_name


def config_path(config_dir: Path) -> Path:
    return config_dir / "config.json"


# =========================
# Data models
# =========================
@dataclass(frozen=True)
class Profile:
    name: str
    excluded: List[str]
    public_key_pem: str

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "excluded": self.excluded,
            "public_key_pem": self.public_key_pem,
        }

    @staticmethod
    def from_dict(d: dict) -> "Profile":
        excluded_raw = [str(x).strip() for x in d.get("excluded", []) if str(x).strip()]
        excluded_raw = list(dict.fromkeys(excluded_raw))  # remove duplicates, keep order

        if len(excluded_raw) > MAX_EXCLUSIONS_PER_PERSON:
            raise ValueError(f"Only {MAX_EXCLUSIONS_PER_PERSON} exclusion allowed per person.")

        return Profile(
            name=str(d["name"]).strip(),
            excluded=excluded_raw,
            public_key_pem=str(d["public_key_pem"]),
        )


@dataclass(frozen=True)
class Assignment:
    name: str  # recipient of file (the giver)
    ciphertext_b64: str

    def to_dict(self) -> dict:
        return {"name": self.name, "ciphertext_b64": self.ciphertext_b64}

    @staticmethod
    def from_dict(d: dict) -> "Assignment":
        return Assignment(name=str(d["name"]).strip(), ciphertext_b64=str(d["ciphertext_b64"]).strip())


# =========================
# Crypto helpers
# =========================
def generate_rsa_keypair() -> Tuple[object, object]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def public_key_to_pem(public_key) -> str:
    pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return pem.decode("utf-8")


def save_private_key_encrypted(private_key, path: Path, password: str) -> None:
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(password.encode("utf-8")),
    )
    path.write_bytes(pem)


def load_private_key_encrypted(path: Path, password: str):
    return serialization.load_pem_private_key(path.read_bytes(), password=password.encode("utf-8"))


def encrypt_for_public_key(public_key_pem: str, message: str) -> str:
    public_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    ct = public_key.encrypt(
        message.encode("utf-8"),
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    return base64.b64encode(ct).decode("utf-8")


def decrypt_with_private_key(private_key, ciphertext_b64: str) -> str:
    ct = base64.b64decode(ciphertext_b64.encode("utf-8"))
    pt = private_key.decrypt(
        ct,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    return pt.decode("utf-8")


# =========================
# Master password storage (PBKDF2)
# =========================
PBKDF2_ITERS = 200_000

CFG_REQUIRED_KEYS = {"name", "salt_b64", "hash_b64", "private_key_filename", "public_key_pem"}


def pbkdf2_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERS)


def verify_password(password: str, salt_b64: str, hash_b64: str) -> bool:
    salt = base64.b64decode(salt_b64)
    expected = base64.b64decode(hash_b64)
    got = pbkdf2_hash(password, salt)
    return secrets.compare_digest(got, expected)


def load_config(config_dir: Path) -> Optional[dict]:
    p = config_path(config_dir)
    if not p.exists():
        return None
    try:
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict) or not CFG_REQUIRED_KEYS.issubset(cfg.keys()):
            return None
        return cfg
    except Exception:
        return None


def save_config(config_dir: Path, cfg: dict) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path(config_dir).write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def get_private_key_path(config_dir: Path, cfg: dict) -> Path:
    return config_dir / str(cfg["private_key_filename"])


# =========================
# Setup API
# =========================
def is_initialized(config_dir: Optional[Path] = None) -> bool:
    config_dir = config_dir or get_app_config_dir()
    return load_config(config_dir) is not None


def initialize_once(
    name: str,
    master_password: str,
    *,
    config_dir: Optional[Path] = None,
    overwrite: bool = False,
) -> dict:
    """
    First-run setup.
    - Stores config (name + password hash + public key)
    - Generates keypair
    - Saves private key ENCRYPTED next to config.json (no prompts)
    - If already initialized and overwrite=False -> raises
    """
    config_dir = config_dir or get_app_config_dir()
    existing = load_config(config_dir)
    if existing and not overwrite:
        raise RuntimeError("Already initialized. Master password and name cannot be changed.")

    name = name.strip()
    if not name:
        raise ValueError("Name cannot be empty.")
    if not master_password:
        raise ValueError("Master password cannot be empty.")

    private_key, public_key = generate_rsa_keypair()
    public_pem = public_key_to_pem(public_key)

    salt = secrets.token_bytes(16)
    h = pbkdf2_hash(master_password, salt)

    private_key_filename = f"{name}.private.pem"
    private_key_path = config_dir / private_key_filename

    config_dir.mkdir(parents=True, exist_ok=True)
    save_private_key_encrypted(private_key, private_key_path, master_password)

    cfg = {
        "version": 1,
        "name": name,
        "salt_b64": base64.b64encode(salt).decode("utf-8"),
        "hash_b64": base64.b64encode(h).decode("utf-8"),
        "private_key_filename": private_key_filename,
        "public_key_pem": public_pem,
        "note": "Master password cannot be changed. If lost, private key cannot decrypt assignments.",
    }
    save_config(config_dir, cfg)
    return cfg


def authenticate(master_password: str, *, config_dir: Optional[Path] = None) -> bool:
    config_dir = config_dir or get_app_config_dir()
    cfg = load_config(config_dir)
    if not cfg:
        return False
    return verify_password(master_password, cfg["salt_b64"], cfg["hash_b64"])


def get_my_identity(*, config_dir: Optional[Path] = None) -> Profile:
    config_dir = config_dir or get_app_config_dir()
    cfg = load_config(config_dir)
    if not cfg:
        raise RuntimeError("Not initialized.")
    return Profile(name=cfg["name"], excluded=[], public_key_pem=cfg["public_key_pem"])


# =========================
# Profile / Assignment file I/O
# =========================
def export_profile(
    excluded_text: str,
    output_path: Path,
    *,
    config_dir: Optional[Path] = None,
) -> None:
    """
    Exports .ssprofile.json containing name, exclusions, public_key_pem.
    excluded_text: "Ana;Bogdan"
    """
    config_dir = config_dir or get_app_config_dir()
    cfg = load_config(config_dir)
    if not cfg:
        raise RuntimeError("Not initialized.")

    excluded = [x.strip() for x in excluded_text.split(";") if x.strip()]
    prof = Profile(name=cfg["name"], excluded=excluded, public_key_pem=cfg["public_key_pem"])

    output_path.write_text(json.dumps(prof.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def import_profile(path: Path) -> Profile:
    d = json.loads(path.read_text(encoding="utf-8"))
    prof = Profile.from_dict(d)
    if not prof.name:
        raise ValueError("Profile name empty.")
    if "BEGIN PUBLIC KEY" not in prof.public_key_pem:
        # very light sanity check
        raise ValueError("Invalid public key in profile.")
    return prof


def export_assignment(assignment: Assignment, path: Path) -> None:
    path.write_text(json.dumps(assignment.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def import_assignment(path: Path) -> Assignment:
    d = json.loads(path.read_text(encoding="utf-8"))
    return Assignment.from_dict(d)


# =========================
# Pairing generation (leader)
# =========================
def is_single_cycle(assign: Dict[str, str]) -> bool:
    start = next(iter(assign))
    seen = set()
    cur = start
    while cur not in seen:
        seen.add(cur)
        cur = assign[cur]
    return cur == start and len(seen) == len(assign)


def generate_pairing(
    profiles: List[Profile],
    mode: str = "single",  # "single" (one big loop) or "multi"
    max_tries: int = 50_000,
) -> Dict[str, str]:
    people = [p.name for p in profiles]
    if len(set(people)) != len(people):
        raise ValueError("Duplicate participant names found in imported profiles.")
    if len(people) < 2:
        raise ValueError("Need at least 2 participants.")

    exclusions: Dict[str, Set[str]] = {p.name: set(p.excluded) for p in profiles}

    for _ in range(max_tries):
        receivers = people[:]
        random.shuffle(receivers)
        assign = dict(zip(people, receivers))

        ok = True
        for giver, rec in assign.items():
            if giver == rec or rec in exclusions.get(giver, set()):
                ok = False
                break
        if not ok:
            continue
        if mode == "single" and not is_single_cycle(assign):
            continue
        return assign

    raise RuntimeError("No valid pairing found (too many exclusions?).")


def build_encrypted_assignments(
    profiles: List[Profile],
    pairing: Dict[str, str],
    message_template: str = "You are Secret Santa for: {receiver}",
) -> Dict[str, Assignment]:
    """
    Returns {giver_name: Assignment(ciphertext)} using each giver's public key.
    """
    by_name = {p.name: p for p in profiles}
    out: Dict[str, Assignment] = {}

    for giver, receiver in pairing.items():
        prof = by_name[giver]
        msg = message_template.format(receiver=receiver, giver=giver)
        ct_b64 = encrypt_for_public_key(prof.public_key_pem, msg)
        out[giver] = Assignment(name=giver, ciphertext_b64=ct_b64)

    return out


# =========================
# Participant decrypt
# =========================
def decrypt_assignment_for_me(
    assignment: Assignment,
    master_password: str,
    *,
    config_dir: Optional[Path] = None,
) -> str:
    """
    Decrypts an assignment using local encrypted private key.
    """
    config_dir = config_dir or get_app_config_dir()
    cfg = load_config(config_dir)
    if not cfg:
        raise RuntimeError("Not initialized.")
    if not verify_password(master_password, cfg["salt_b64"], cfg["hash_b64"]):
        raise ValueError("Master password incorrect.")

    priv_path = get_private_key_path(config_dir, cfg)
    if not priv_path.exists():
        raise FileNotFoundError(f"Private key not found: {priv_path}")

    private_key = load_private_key_encrypted(priv_path, master_password)
    return decrypt_with_private_key(private_key, assignment.ciphertext_b64)
