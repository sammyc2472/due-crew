-- 3.11.0, messages while studying are a beta: who is in it (people.ts putBeta, chat.ts inBeta).
-- A row is one person the admin added; it goes with the account. CHAT_ALL = "1" opens messages to everyone.
CREATE TABLE beta (
  uid TEXT PRIMARY KEY,
  at INTEGER NOT NULL
);
