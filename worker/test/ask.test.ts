// 3.11.0: an ask may be for one person. Its owner's week keeps who it's for; the board hands it to that
// person alone (marked theirs, without the name), and to nobody else.

import { beforeEach, describe, expect, it } from "vitest";
import { WEEK, befriend, db, person } from "./helpers";

type P = Awaited<ReturnType<typeof person>>;
let sam: P, dre: P, mo: P;
const TODAY = new Date().toISOString().slice(0, 10);

beforeEach(async () => {
  [sam, dre, mo] = await Promise.all(["sam", "dre", "mo"].map((u) => person(u)));
  for (const [a, b] of [[sam, dre], [dre, sam], [sam, mo], [mo, sam]] as [P, P][]) await befriend(a, b);
});

const flagsFor = async (reader: P) =>
  ((await reader.call("GET", "/board")).body.friends.find((f: any) => f.uid === "sam").week?.tricky ?? []) as any[];

describe("an ask for one person", () => {
  it("is kept with who it's for, and handed to them alone", async () => {
    const week = { ...WEEK(TODAY), tricky: [{ guid: "g1", deck: "Geo", at: TODAY, q: "why?", to: "dre" }, { guid: "g2", deck: "Geo", at: TODAY }] };
    expect((await sam.call("POST", "/sync", { week })).status).toBe(200);
    const stored = JSON.parse((await db().prepare("SELECT doc FROM weeks WHERE uid = 'sam'").first<string>("doc"))!);
    expect(stored.tricky).toEqual([{ guid: "g1", deck: "Geo", at: TODAY, q: "why?", to: "dre" }, { guid: "g2", deck: "Geo", at: TODAY }]);
    expect(await flagsFor(dre)).toEqual([{ guid: "g1", deck: "Geo", at: TODAY, q: "why?", mine: true }, { guid: "g2", deck: "Geo", at: TODAY }]);
    expect(await flagsFor(mo)).toEqual([{ guid: "g2", deck: "Geo", at: TODAY }]);
  });

  it("alone on a week, leaves nothing for anyone else", async () => {
    await sam.call("POST", "/sync", { week: { ...WEEK(TODAY), tricky: [{ guid: "g1", deck: "", at: TODAY, to: "dre" }] } });
    expect(await flagsFor(mo)).toEqual([]);
    expect((await flagsFor(dre)).map((t) => t.guid)).toEqual(["g1"]);
  });

  it("the board says it's taken, and how many asks stay open; the tip still takes it down", async () => {
    expect((await sam.call("GET", "/board")).body.askTo).toBe(12);
    await sam.call("POST", "/sync", { week: { ...WEEK(TODAY), tricky: [{ guid: "g1", deck: "", at: TODAY, to: "dre" }] } });
    expect((await dre.call("POST", "/cheers/sam", { emoji: "💡", note: "start of the tubule", guid: "g1" })).status).toBe(200);
    expect(await flagsFor(dre)).toEqual([]);
  });

  // 3.11.3: or for one squad of mine: its members who are my mutual friends, and nobody else
  it("for a squad: handed to its members in my crew, never to a friend outside it or a member who isn't a friend", async () => {
    const zo = await person("zo");  // in the squad, not sam's friend
    const sq = (await sam.call("POST", "/squads", { name: "MS2" })).body;
    for (const p of [dre, zo]) expect((await p.call("POST", `/squads/${sq.id}/join`, { code: sq.code })).status).toBe(200);
    const week = { ...WEEK(TODAY), tricky: [{ guid: "g1", deck: "Geo", at: TODAY, q: "why?", sq: sq.id }] };
    expect((await sam.call("POST", "/sync", { week })).status).toBe(200);
    expect(await flagsFor(dre)).toEqual([{ guid: "g1", deck: "Geo", at: TODAY, q: "why?", mine: true }]);
    expect(await flagsFor(mo)).toEqual([]);  // a friend, not in the squad
    expect((await zo.call("GET", "/board")).body.friends).toEqual([]);  // in the squad, not a friend: no week at all
    // the day's first board says who a squad ask reaches: its members who are my mutual friends
    const first = (await sam.call("GET", "/board?decks=1")).body;
    expect(first.askSq).toBe(true);
    expect(first.squads).toEqual([{ id: sq.id, name: "MS2", founder: "sam", crew: ["dre"] }]);
    // one or the other, and a squad has to look like one
    for (const bad of [{ sq: sq.id, to: "dre" }, { sq: "not a squad!" }, { sq: 5 }])
      expect((await sam.call("POST", "/sync", { week: { ...WEEK(TODAY), tricky: [{ guid: "g1", deck: "", at: TODAY, ...bad }] } })).status).toBe(400);
  });
});
