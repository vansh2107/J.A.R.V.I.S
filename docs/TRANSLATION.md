# Translation System

JARVIS can translate text between any two languages using Google Translate. No API key required. Source language is always auto-detected.

---

## Commands

```
translate <text>
translate <text> to <language>
```

**Examples:**
```
> translate hola
JARVIS: "hola" in English is "hello"

> translate hello to hindi
JARVIS: "hello" in Hindi is "नमस्ते"

> translate नमस्ते to french
JARVIS: "नमस्ते" in French is "Bonjour"

> translate bonjour to japanese
JARVIS: "bonjour" in Japanese is "こんにちは"
```

---

## Behaviour

| Scenario | Result |
|----------|--------|
| No target language given | Translates to **English** (default) |
| Source language | **Auto-detected** — never needs to be specified |
| API unavailable | Clean error message, no crash |
| Empty text | Prompts for input |

---

## Supported Languages (60+)

| Language | Code | Language | Code |
|----------|------|----------|------|
| English | en | Hindi | hi |
| French | fr | Spanish | es |
| German | de | Italian | it |
| Portuguese | pt | Russian | ru |
| Japanese | ja | Chinese | zh-CN |
| Arabic | ar | Korean | ko |
| Dutch | nl | Turkish | tr |
| Polish | pl | Swedish | sv |
| Greek | el | Hebrew | iw |
| Thai | th | Vietnamese | vi |
| Bengali | bn | Urdu | ur |
| Punjabi | pa | Gujarati | gu |
| Marathi | mr | Tamil | ta |
| Telugu | te | Kannada | kn |
| Malayalam | ml | Nepali | ne |
| Persian/Farsi | fa | Ukrainian | uk |
| Czech | cs | Hungarian | hu |
| Romanian | ro | Bulgarian | bg |
| Croatian | hr | Serbian | sr |
| Afrikaans | af | Swahili | sw |
| Amharic | am | Somali | so |

Full list: 60+ languages in `TranslationEngine.LANG_CODES`.

---

## How It Works

```
User: "translate hello to hindi"
    ↓
IntentRouter classifies:
  intent: "translate"
  entities: { text: "hello", target_language: "hindi" }
    ↓
TranslationEngine.translate("hello", "hindi")
  → resolves "hindi" → BCP-47 code "hi"
  → GET translate.googleapis.com/translate_a/single
      ?client=gtx&sl=auto&tl=hi&dt=t&q=hello
  → returns ("नमस्ते", "en")
    ↓
JARVIS: "hello" in Hindi is "नमस्ते"
```

### API Details

- **Endpoint:** `translate.googleapis.com/translate_a/single`
- **Client:** `gtx` (free, no key required)
- **Source language:** `sl=auto` (always auto-detected)
- **Timeout:** 5 seconds
- **No quota limits** for normal usage

---

## Error Handling

| Error | Response |
|-------|----------|
| Network timeout | "Translation system is currently unavailable, Boss." |
| HTTP error | "Translation failed, Boss." |
| Empty text | "What exactly do you want me to translate, Boss?" |
| Unknown language name | Falls back to raw value as BCP-47 code |

---

## Logging

Every translation is logged to `logs.json`:

```json
{
  "command": "translate hello to hindi",
  "intent": "translate",
  "text": "hello",
  "target": "hindi",
  "detected_lang": "en",
  "success": true,
  "timestamp": "2026-05-04 14:32:11"
}
```

---

## Technical Reference

### TranslationEngine Class

```python
TranslationEngine.translate(text: str, target: str = "english") -> tuple
# Returns: (translated_text, detected_lang_code)
# On failure: (error_message, None)

TranslationEngine._resolve_lang_code(lang_name: str) -> str
# Converts "hindi" → "hi", "french" → "fr", etc.
```

### Intent Router Prompt Examples

```
Input: "translate hello to hindi"
Output: {"type":"command","intent":"translate","entities":{"text":"hello","target_language":"hindi"},"confidence":95}

Input: "translate bonjour"
Output: {"type":"command","intent":"translate","entities":{"text":"bonjour"},"confidence":90}
```

---

## Use Cases

### 1. Quick Word Lookup
```
> translate ephemeral
JARVIS: "ephemeral" in English is "ephemeral"
        (already English — or use target language)

> translate ephemeral to hindi
JARVIS: "ephemeral" in Hindi is "क्षणिक"
```

### 2. Multilingual Messaging
```
> translate I will be late to spanish
JARVIS: "I will be late" in Spanish is "Llegaré tarde"
```

### 3. Reading Foreign Text
```
> translate 你好世界
JARVIS: "你好世界" in English is "Hello World"
```

### 4. Learning Languages
```
> translate good morning to japanese
JARVIS: "good morning" in Japanese is "おはようございます"
```

---

**See also:**
- [Architecture](ARCHITECTURE.md) — How intent routing works
- [Examples](EXAMPLES.md) — More command examples
