"""Strict presentation preferences; never mutate inference settings or load models."""
DEFAULTS = {"theme":"dark", "ui_accent":"neutral", "ui_density":"comfortable", "ui_chat_font_size":15, "ui_content_width":860,
 "ui_sidebar":"expanded", "ui_inspector":"contextual", "ui_motion":"system", "ui_message_details":"minimal", "ui_code_wrap":False,
 "ui_reasoning_summary":"collapsed", "ui_status_bar":"shown", "ui_user_name":"", "ui_welcome":"pending",
 "ui_font":"", "ui_chat_font":"", "ui_code_font_size":13}
# Accent swatches; "neutral" keeps the monochrome look. "sage" stays valid for configs saved before 2026-11-28.
ACCENTS = ("neutral","blue","green","sage","yellow","orange","pink","purple","red")
CHOICES = {"theme":("dark","light"), "ui_accent":ACCENTS, "ui_density":("comfortable","compact"), "ui_sidebar":("expanded","collapsed"),
 "ui_inspector":("contextual","manual"), "ui_motion":("system","reduced"), "ui_message_details":("minimal","detailed"),
 "ui_reasoning_summary":("collapsed","expanded","hidden"), "ui_status_bar":("shown","hidden"), "ui_welcome":("pending","done")}
RANGES = {"ui_chat_font_size":(13,20), "ui_content_width":(640,1120), "ui_code_font_size":(11,18)}
# Font family names end up inside a CSS string, so only letters, digits and a few separators are allowed.
FONT_KEYS = ("ui_font","ui_chat_font")
def font_name(value):
 if type(value) is not str or len(value)>64 or any(not(ch.isalnum() or ch in " ._-+&") for ch in value): raise ValueError("Unsupported font name")
 return " ".join(value.split())
def validate(values):
 if type(values) is not dict or not values or set(values)-set(DEFAULTS): raise ValueError("Unknown or empty appearance preference object")
 result={}
 for key,value in values.items():
  if key in CHOICES and (type(value) is not str or value not in CHOICES[key]): raise ValueError("Unsupported "+key)
  if key in RANGES and (type(value) is not int or not RANGES[key][0]<=value<=RANGES[key][1]): raise ValueError("Out of range "+key)
  if key=='ui_code_wrap' and type(value) is not bool: raise ValueError("Code wrap must be boolean")
  if key in FONT_KEYS: value=font_name(value)
  if key=='ui_user_name':
   if type(value) is not str: raise ValueError("Name must be text")
   value=' '.join(''.join(ch for ch in value if ch.isprintable()).split())[:40]
  result[key]=value
 return result

def read(config):
 result=dict(DEFAULTS)
 for key in DEFAULTS:
  try: result.update(validate({key:config[key]}))
  except (ValueError,KeyError): pass
 return result
