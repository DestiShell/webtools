import base64
import os

def update_assets():
    with open('home.html.tmp', 'rb') as f:
        new_b64 = base64.b64encode(f.read()).decode('utf-8')
    
    with open('web_assets.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Update home.html
    start_marker = '"home.html": "'
    end_marker = '",'
    start_pos = content.find(start_marker) + len(start_marker)
    end_pos = content.find(end_marker, start_pos)
    
    if start_pos < len(start_marker) or end_pos == -1:
        print("Markers not found!")
        return
        
    new_content = content[:start_pos] + new_b64 + content[end_pos:]
    
    with open('web_assets.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("Updated web_assets.py successfully")

if __name__ == "__main__":
    update_assets()
