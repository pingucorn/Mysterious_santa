# 🎄 Mysterious Santa

A **simple, secure Secret Santa desktop app** built with **Python**.

The application works **without a server** and uses **public‑key cryptography** so only the intended participant can read their assignment.

---

## ✨ Features

- GUI built with **CustomTkinter**
- Local RSA key generation (no data leaves your computer)
- Encrypted Secret Santa assignments
- One optional exclusion per participant
- Santa Helper can generate pairings without seeing assignments
- Themeable UI (TOML themes)
- No popup spam — messages are shown inside the UI

---

## 📦 Installation

**Python 3.10+ required**

```bash
pip install -r requirements.txt
```

Run the app:

```bash
python app_frontend.py
```

---

## 📁 Project structure

```
MysteriousSanta/
├── app_frontend.py   # GUI application (run this)
├── backend.py        # Crypto, pairing logic, file handling
├── themes/
│   ├── theme_default.toml
│   └── theme_christmas.toml
├── requirements.txt
├── LICENSE
└── README.md
```

---

## 🔐 Security note

- Private keys are encrypted with a master password
- The Santa Helper **cannot read assignments**
- This project is for educational and recreational use
- It has not been formally security‑audited

---

## 📜 License

MIT License

---

🎁 Made for fun, learning, and fair Secret Santa gifting.

