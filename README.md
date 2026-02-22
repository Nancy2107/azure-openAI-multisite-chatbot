# 🤖 Azure OpenAI FAQ Chatbot (Playwright Automation)

AI-powered FAQ chatbot built using **FastAPI** and **Azure OpenAI**.  
The system answers questions using structured FAQ data and, when needed, performs automated multi-site searches across official domains to extract relevant information.  
A hybrid extraction pipeline (Playwright + BeautifulSoup) gathers content from multiple sources and generates a consolidated AI-driven response.

Designed to simulate an agent-like workflow that retrieves, validates, and summarizes information from multiple official sources.
---

## 🚀 Overview

This project demonstrates an enterprise-style chatbot workflow:

- FAQ-based response generation
- Azure OpenAI integration
- Automated fallback using Playwright
- FastAPI REST backend
- Static web interface

Instead of relying on public search APIs, this version uses controlled browser automation to retrieve contextual information before generating AI responses.

---

## 🧱 Tech Stack

- **Backend:** Python, FastAPI
- **AI:** Azure OpenAI
- **Automation:** Playwright
- **Frontend:** HTML, CSS, JavaScript
- **Configuration:** dotenv (.env)

---

## 📁 Project Structure
├── main.py
├── utils.py
├── multi_site_search.py
├── faq_data.py
├── static/
├── requirements.txt
└── Dockerfile

---

## ⚙️ Setup

### 1. Clone Repository
git clone https://github.com/Nancy2107/azure-openAI-faq-chatbot.git  
cd azure-openAI-faq-chatbot

### 2. Create `.env` File
AZURE_OPENAI_API_KEY,  
AZURE_OPENAI_ENDPOINT,  
AZURE_OPENAI_API_VERSION=2023-12-01-preview

### 3. Install Dependencies
pip install -r requirements.txt
pip install googlesearch-python
python -m pip install fastapi uvicorn openai pydantic numpy python-dotenv

### 4. Install Playwright Browsers
pip install playwright

### 5. If any proxy related issues occur
pip uninstall httpx -y
pip install httpx==0.27.0

### 6. Run Server
python -m uvicorn main:app --reload

---

## 👩‍💻 Author

Nancy Sheth  
Full Stack Developer
