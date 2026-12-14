// Whether the first-run welcome opens: checked at startup, while welcome.jsx itself loads only when it does.
export function shouldWelcome(preferences, chats, chatsLoaded) {
  if (!chatsLoaded || preferences?.ui_welcome !== "pending") return false;
  return (chats || []).every(chat => chat?.empty);
}
