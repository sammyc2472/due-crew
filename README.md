<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo/svg/due-crew-logo-dark.svg">
  <img alt="Due Crew" src="docs/logo/svg/due-crew-logo.svg" width="220">
</picture>

Your friends' studying next to yours, on Anki's Decks screen.

<img alt="The Due Crew board on the Decks screen, your day folded above it" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/board.png?v=12" width="600">

Studying for a big exam is more fun with friends! Due Crew puts yours
right under your decks. Nobody's alone at 11pm with 400 cards left.

Friends only. Your cards never leave your computer.

## Get it

In Anki: Tools → Add-ons → Get Add-ons, code **2035408484**. Restart,
sign in with your email, send a friend your invite. Two minutes, no
password.

## Study plans

<img alt="You › Plans: a plan's week, today's assignments open" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/plans.png?v=10" width="600">

## Your AI app

<img alt="You › AI: a lecture from your AI app waiting for your yes, and the apps connected" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/ai.png?v=1" width="600">

Connect Claude, ChatGPT or Gemini to your Anki. Ask if you're on track
for your exam. Hand it Thursday's slides and get the cards ready for
Thursday, pictures, audio and image occlusion included. Every change
waits for your yes in Anki.

## Magic search

<img alt="Magic search: heart failure, 27 cards, Study now" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/magic.png?v=2" width="600">

## Insights

<img alt="You › Insights: what you know by topic, and your reviews for the weeks ahead" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/insights.png?v=3" width="600">

## Pip Party

<img alt="You › Party: three games, and a map of your deck to pick the night's topics from" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/party.png?v=2" width="600">

## Cheers

<img alt="A cheer landing" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/flurry.png" width="600">

## Study rooms

<img alt="A study room in Anki's top bar" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/room.png?v=2" width="420">

## Study soundtrack

<img alt="The dance floor: your Pip at the booth, your crew's Pips with their songs" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/dance.png?v=1" width="420">

## Squad bingo

<img alt="A squad's bingo card with a line" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/bingo.png?v=3" width="600">

## Pip

<img alt="Pip's closet: hats, glasses and costumes earned by showing up" src="https://raw.githubusercontent.com/sammyc2472/due-crew/main/docs/images/closet.png?v=1" width="600">

## And more

- **Tips.** Write down what made a card click. It shows up the next
  time you miss it, and for a friend who misses it too.
- **Good-luck cards** the night before a friend's exam.
- **Today.** What's due, your plan and your to-dos in one list.
- **Fifteen?** One button, fifteen minutes. Good for starting.
- **Why isn't this card showing?** Right-click it in Browse and find
  out.
- **Scrapbook.** Everything your friends sent you, kept by month.
- **Heat map.** Your year of reviews under the deck list, and your
  crew's days beside it. The idea is the Review Heatmap add-on's, by
  Glutanimate; none of its code is used here.
- **Pick your colour.** Six of them, and every picture here is a
  different one.
- **Out loud (Beta).** Pip reads you the card and you say the answer.
  English only. It's a separate download, about 560 MB, and only if you
  ask for it.

## Privacy

- Your stats go only to people you've added and squads you join.
  Anyone else sees your name and emoji, nothing more.
- You choose what to share in Settings → Privacy, and you can pause
  any time.
- Due Crew never sends card text anywhere. A friend sees a card's text
  only if they have the same card. A plan stores card IDs, and each
  follower's Anki looks them up in its own deck.
- An AI app you connect reads your cards only if you turn that on.
  They go from your computer to that app, never to Due Crew.
- Out loud listens on your own computer, only while it's on. Nothing you
  say is sent anywhere. It keeps recordings only if you turn on its log,
  and that stays on your computer unless you send it to someone.
- Insights, your topic map, your year and your bingo progress stay on
  your computer.
- Your email is only used to sign you in.
- Your to-dos are saved with your settings so all your computers have
  them. Only you see them.
- If you write in for help, SC, who runs Due Crew, can look up your
  account, your squads and who's on your crew list. Never how you
  study. Each look is logged.
- Feedback you send goes to SC with your name.
- Deleting your account deletes your data. Accounts with no activity
  for 12 months (24 when paused) are deleted too. Opening Anki with
  Due Crew on, or signing in at duecrew.com, counts as activity.

The add-on and server are on
[GitHub](https://github.com/sammyc2472/due-crew).

## Development

Plain Python and Anki hooks, no build step. The server is a Cloudflare
Worker in `worker/`, duecrew.com is `site/`. Tests:
`python3 tests/test_due_crew.py`, and `npx vitest run` in `worker/`. See
`tests/README.md`.

## License

The add-on is MIT. The server and site (`worker/`, `site/`) are
[PolyForm Shield 1.0.0](https://polyformproject.org/licenses/shield/1.0.0).
Copyright (c) 2026 SC.

**Name, logo and Pip.** The licences above cover Due Crew's code, not its
name or look. "Due Crew", the Seven days logo, and Pip (its name and how it
looks) are trademarks of SC and aren't part of either licence;
from 17 October 2026 the logo's and Pip's artwork is all rights reserved
too (LICENSE lists the files). You're welcome to build on the code, but
give your version its own name, logo and characters so no one mistakes it
for Due Crew. You can always say what it's based on ("based on Due Crew").
