"""Pip at the little window and in the offer: the person's own, their color and what it's wearing, with headphones on."""
import re

from .. import app, board, closet, sev

POSES = {"ask": "ready", "listen": "peek", "talk": "hello", "cheer": "cheer"}


def art(name, night=False):
    """The drawing for "ask", "listen", "talk" or "cheer"."""
    conf = app.cfg()
    look = board.my_look(conf)
    # Headphones for the job, unless something is on its head already.
    if not closet.costume(look) and not any(closet.places(k) & closet.places("headphones") for k in look):
        look = closet.wear(look, "headphones")
    drawn = sev.still(POSES[name], accent=board.accent_pair(conf.get("accent"))[bool(night)], look=look)
    return re.sub(r'width="80" height="80" viewBox="[^"]*"', 'viewBox="8 0 64 76"', drawn, count=1)
