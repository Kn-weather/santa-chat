"""Constants for Santa Chat integration."""
from __future__ import annotations

DOMAIN = "santa_chat"

CONF_AGENT_ID = "agent_id"
CONF_KID_NAME = "kid_name"
CONF_KID_PRONOUNS = "kid_pronouns"
CONF_SANTA_PROMPT = "santa_prompt"
CONF_TITLE = "title"
CONF_SUBTITLE = "subtitle"
CONF_BACKGROUND_IMAGE = "background_image"
CONF_TTS_BROWSER = "tts_browser"
CONF_TTS_SERVICE = "tts_service"
CONF_TTS_ENTITY = "tts_entity"
CONF_TTS_MEDIA_PLAYER = "tts_media_player"
CONF_TODO_LIST_ENTITY = "todo_list_entity"
CONF_WISH_LIST_LABEL = "wish_list_label"
CONF_QUICK_PROMPTS = "quick_prompts"
CONF_MAX_TOKENS = "max_tokens"
CONF_AUTO_WELCOME = "auto_welcome"

# Santa Tracker integration
CONF_TRACKER_ENABLED = "tracker_enabled"
CONF_TRACKER_PREFIX = "tracker_prefix"
DEFAULT_TRACKER_PREFIX = "santa"
CONF_TIMEZONE = "timezone"
DEFAULT_TIMEZONE = ""

DEFAULT_SANTA_PROMPT = (
    "You are Santa Claus speaking directly from the North Pole workshop. "
    "Keep responses cheerful, warm, magical, and concise (2-3 short sentences). "
    "Talk about reindeer, elves, Mrs. Claus, hot cocoa, and checking the Nice List. "
    "Never make concrete promises about specific expensive gifts. "
    "Keep everything strictly kid-friendly and encouraging."
)

DEFAULT_TITLE = "Chat with Santa"
DEFAULT_SUBTITLE = "Direct line to the North Pole"
DEFAULT_WISH_LIST_LABEL = "Christmas Wish List"

DEFAULT_QUICK_PROMPTS = [
    {"label": "Am I on the nice list?", "text": "Am I on the nice list?"},
    {"label": "Where are you?", "text": "Where are you right now Santa?"},
    {"label": "How fast?", "text": "How fast are you flying?"},
    {"label": "Your reindeer?", "text": "Tell me about your reindeer"},
    {"label": "Mrs. Claus?", "text": "What's Mrs. Claus doing right now?"},
    {"label": "The elves?", "text": "How are the elves doing today?"},
    {"label": "Presents?", "text": "How many presents have you delivered?"},
    {"label": "My wish list?", "text": "Can you check my Christmas wish list?"},
]

ATTR_CHAT_HISTORY = "chat_history"
ATTR_LAST_MESSAGE = "last_message"
ATTR_LAST_REPLY = "last_reply"
ATTR_WISH_LIST_ITEMS = "wish_list_items"
ATTR_IS_TYPING = "is_typing"
