
# 🛍️ Nexus Store — AI Shopping & Order Support

**Nexus Store** is an AI-powered e-commerce prototype that combines online shopping with intelligent customer support.

Users can explore products, receive personalized recommendations, track orders, get automatic status updates, and request refunds through a conversational AI assistant. The platform also includes an admin dashboard for order monitoring, knowledge management, and agent activity review.

**Built with:** Python · FastAPI · Agno · LM Studio · RAG · JavaScript

## 📖 User Manual

For detailed installation instructions and guidance on using
the storefront, AI assistant, and admin dashboard, refer to
the user manual below.

[📄 Download User Manual](https://docs.google.com/document/d/1Y8inVdJ58j3xSLDcq2e3xM4I2JAGv7cw/edit?usp=drive_link&ouid=100236623612983213715&rtpof=true&sd=true)

---

## 🚀 Getting Started

### 1. Prerequisites

- Python 3.10 or newer
- pip
- LM Studio (optional, for the live AI assistant)

### 2. Create a Virtual Environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure LM Studio (Optional)

Start the local server in LM Studio with the following configuration:

| Setting | Value |
|---|---|
| Base URL | `http://localhost:1235/v1` |
| Model | `google/gemma-4-e2b` |
| API Key | `not-needed` |

> 💡 If LM Studio is unavailable, Nexus automatically switches to its local fallback system with limited assistant functionality.

### 5. Run the Application

```bash
uvicorn main:app --reload
```

🌐 **Open in your browser:** [http://127.0.0.1:8000](http://127.0.0.1:8000)

---

## 🔐 Default Admin Login

| Credential | Value |
|---|---|
| User ID | `admin123` |
| Password | `admin123pass` |

These credentials are created when `admins.csv` does not already exist.

> ⚠️ Default credentials are intended for demonstration purposes only.

---

🎉 **You're ready to explore Nexus Store!**

## ✨ Features

### 👤 User Panel
- Browse, search, and filter products.
- Manage cart and checkout.
- Secure signup and login.
- Receive order confirmation and status notifications.

### 🤖 AI Assistant
- Personalized product recommendations.
- Order tracking using `monitoring.csv`.
- Automatic follow-up notifications on status changes.
- Refund requests stored in `escalations.csv`.
- Persistent memory of the last **5 conversation turns** per user.
- Fallback support when LM Studio is unavailable.

### 🛡️ Admin Panel
- Create and manage admin accounts.
- Monitor and update order statuses.
- Upload, read, and delete RAG knowledge files.
- Review and download agent activity logs.
- AI-assisted monitoring and knowledge management.

## 💬 Try Asking the Assistant

| Query | Action |
|---|---|
| Recommend a laptop for coding. | Product recommendation |
| Where is my order? | Order tracking |
| Notify me when my order ships. | Follow-up monitoring |
| I want a refund. | Refund escalation |

## ⚙️ How It Works

- **Order tracking:** Retrieves the latest status from `monitoring.csv`.
- **Follow-up:** Checks for status changes every 5 seconds and displays website notifications.
- **Refund:** Validates order ownership and prevents duplicate requests.
- **RAG:** Uses text-based knowledge files to provide relevant responses.

## 🧰 Tech Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI |
| AI Agent | Agno |
| Local LLM | LM Studio |
| Storage | CSV files |
| Knowledge | RAG |

## 🚀 Future Improvements

- Database integration
- WebSocket notifications
- Real payment gateway
- Improved agent accuracy and security

> **Note:** This is a working prototype. Actual payment processing is not integrated.

---

**Developed by Dhruv Singh**
