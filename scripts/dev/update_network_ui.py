import base64
import os

def update():
    with open('network_ui.html', 'rb') as f:
        new_b64 = base64.b64encode(f.read()).decode('utf-8')
    
    with open('web_assets.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    start_marker = '"network_ui.html": "'
    end_marker = '",'
    
    start_pos = content.find(start_marker)
    if start_pos == -1:
        print("Marker not found!")
        return
        
    start_pos += len(start_marker)
    end_pos = content.find(end_marker, start_pos)
    
    new_content = content[:start_pos] + new_b64 + content[end_pos:]
    
    with open('web_assets.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("Updated web_assets.py with network_ui.html successfully")

if __name__ == '__main__':
    update()
