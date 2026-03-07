import codecs
import re

with codecs.open('theme.py', 'r', 'utf-8') as f:
    text = f.read()

# Add indentation to every line
indented_text = '\n'.join('    ' + line for line in text.split('\n'))

new_file = f"""def get_theme(theme_name='theme-standard'):
{indented_text}
    
    # Modification for dynamic themes inside the function
    if theme_name == 'theme-light-glass':
        C['bg'] = '#f8fafc'
        C['text'] = '#334155'
        C['text_muted'] = '#64748b'
        C['text_active'] = '#0f172a'
        C['border'] = 'rgba(0, 0, 0, 0.1)'
        C['hover'] = 'rgba(0, 0, 0, 0.05)'
        C['active'] = 'rgba(0, 0, 0, 0.08)'
        C['button_bg'] = '#ffffff'
        C['button_border'] = '#e2e8f0'
    elif theme_name == 'theme-ocean-hybrid':
        C['bg'] = '#0f172a'
        C['accent'] = '#06b6d4'
        C['text'] = '#cbd5e1'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(255, 255, 255, 0.1)'
    elif theme_name == 'theme-sunset':
        C['bg'] = '#1c0a14'
        C['accent'] = '#f43f5e'
        C['text'] = '#e2e8f0'
        C['border'] = 'rgba(255, 255, 255, 0.1)'

    # We must regenerate the STYLESHEET string using the updated C dict
    # We will do this by re-evaluating the string formatting. Luckily it's just a variable.
    # To do this safely, we will just return the modified C, and we can replace the STYLESHEET f-string definition below.
"""

with codecs.open('theme_refactored.py', 'w', 'utf-8') as f:
    f.write(new_file)
print("done")
#1