import os
import random
import sqlite3
import hashlib
import time
from datetime import date, datetime
from typing import Optional

import streamlit as st
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv

# ------------------------------------------------------------
# SpeakBloom AI - English learning platform
# All application logic is intentionally kept in this one file.
# ------------------------------------------------------------

load_dotenv()

st.set_page_config(
    page_title="SpeakBloom AI",
    page_icon="🌸",
    layout="wide",
    initial_sidebar_state="expanded",
)

PINK = "#D96F98"
DARK_PINK = "#B84E79"
PALE_PINK = "#FFF1F6"

st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
      html, body, [class*="css"] {{ font-family: 'DM Sans', sans-serif; }}
      .stApp {{ background: linear-gradient(145deg, #fff9fb 0%, #fff1f6 48%, #fffafd 100%); }}
