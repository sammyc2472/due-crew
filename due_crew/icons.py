"""Small drawn icons more than one part shows, each drawn once. In the colour of the words beside it (currentColor).

CHEER_IC (3.11.8): a cheer, a popper throwing the week's squares. It's on whatever sends one: the pill after a
name, the Cheer window, a crewmate's card, a streak's banner, a room; and on the line about cheers on a shared
picture. The emoji a cheer carries (the ones I pick from, the one that lands) stays that emoji.
duecrew.com's copies are app.js's CHEER_IC and cards.js's CHEER; the suite checks they're the same."""

CHEER_IC = ('<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
            '<path d="M7.2 9.6c.5-1.2 1.6-1 2.7-.1l4.6 4.6c.9 1.1 1.1 2.2-.1 2.7L3.6 21.8c-.9.4-1.8-.5-1.4-1.4Z"/>'
            '<rect x="11.2" y="4.2" width="3.6" height="3.6" rx="1" transform="rotate(18 13 6)"/>'
            '<rect x="16.5" y="9" width="3.6" height="3.6" rx="1" transform="rotate(-14 18.3 10.8)"/>'
            '<rect x="17.5" y="2.6" width="3.6" height="3.6" rx="1" transform="rotate(30 19.3 4.4)"/>'
            '<rect x="10.9" y="1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(-10 12.2 2.3)"/>'
            '<rect x="20.3" y="14.1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(12 21.6 15.4)"/>'
            '</svg>')


def still(svg, color):
    """An icon as a picture of its own, in that colour (a shared card has no words' colour to take)."""
    return svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1).replace("currentColor", color)
