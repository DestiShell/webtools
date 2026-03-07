import codecs

with codecs.open('theme.py', 'r', 'utf-8') as f:
    text = f.read()

# Only do this if it's not already refactored
if "def get_theme" not in text:
    c_def_end = text.find('STYLESHEET = f"""')
    part1 = text[:c_def_end]
    part2 = text[c_def_end:]

    override = """
    # --- DYNAMIC THEME OVERRIDES ---
    if theme_name == 'theme-light-glass':
        C['bg'] = '#f8fafc'
        C['bg_glass'] = 'rgba(255, 255, 255, 0.7)'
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
        C['bg_glass'] = 'rgba(15, 23, 42, 0.7)'
        C['accent'] = '#06b6d4'
        C['text'] = '#cbd5e1'
        C['text_active'] = '#ffffff'
        C['border'] = 'rgba(255, 255, 255, 0.1)'
    elif theme_name == 'theme-sunset':
        C['bg'] = '#1c0a14'
        C['bg_glass'] = 'rgba(42, 18, 21, 0.7)'
        C['accent'] = '#f43f5e'
        C['text'] = '#e2e8f0'
        C['border'] = 'rgba(255, 255, 255, 0.1)'

"""

    part1_indented = '\n'.join('    ' + line for line in part1.split('\n'))
    part2_indented = '\n'.join('    ' + line for line in part2.split('\n'))

    final = "def get_theme(theme_name='theme-standard'):\n" + part1_indented + override + part2_indented + "\n    return C, STYLESHEET\n"

    with codecs.open("theme.py", "w", "utf-8") as f:
        f.write(final)
    print("Refactoring complete.")
else:
    print("theme.py is already refactored.")
#1