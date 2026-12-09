import os
import re
import json
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://v-class.gunadarma.ac.id"
USERNAME = os.getenv("VCLASS_USERNAME", "")
PASSWORD = os.getenv("VCLASS_PASSWORD", "")

def login():
    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    session.headers.update(headers)
    
    login_url = f"{BASE_URL}/login/index.php"
    resp = session.get(login_url)
    token_match = re.search(r'name="logintoken" value="([^"]+)"', resp.text)
    if not token_match:
        raise ValueError("CSRF logintoken not found")
        
    payload = {
        "anchor": "",
        "logintoken": token_match.group(1),
        "username": USERNAME,
        "password": PASSWORD
    }
    post_resp = session.post(login_url, data=payload)
    if "loginerrormessage" in post_resp.text or "login/index.php" in post_resp.url:
        raise PermissionError("Login failed")
        
    return session

def inspect_dashboard(session):
    resp = session.get(f"{BASE_URL}/my/")
    soup = BeautifulSoup(resp.text, "html.parser")
    
    print("=== DASHBOARD INFO ===")
    user_span = soup.find("span", class_="usertext")
    if user_span:
        print(f"Logged in as: {user_span.text.strip()}")
        
    # Check enrolled courses
    courses = []
    # Search for course links
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/course/view.php?id=" in href:
            title = a.get_text().strip()
            if title and (href, title) not in courses:
                courses.append((href, title))
                
    print(f"Total Course links found on dashboard: {len(courses)}")
    for href, title in courses[:15]:
        print(f" - {title}: {href}")
        
    # Also check timeline / calendar upcoming activities if any
    timeline = soup.find("div", {"data-region": "timeline-view"})
    if timeline:
        print("Timeline block detected!")
        
    return courses

if __name__ == "__main__":
    sess = login()
    courses = inspect_dashboard(sess)
