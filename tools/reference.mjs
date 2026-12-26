// The rules of sections 5 and 6 of ugi.md, made to be read and compared, not to be fast.
//
//   legalMoves({ format, ruleset }, { start?, moves }) -> the result of the method `legalMoves`; throws on an illegal move
//
// Its author had read the engines of ligungi and gungi.js before. It shares no code with them or with Komugi, but it could
// share a misreading.
export const RULESETS = {
  'ligungi-0.26': {
    draftDone: 'own-turn',
    draftEnd: 'second-player-done',
    firstMove: 'first-player',
    betrayal: 'all',
    exposeMarshal: false,
    plyLimit: null,
  },
  'gungijs-3.6': {
    draftDone: 'with-placement',
    draftEnd: 'second-player-done',
    firstMove: 'first-player',
    betrayal: 'any-if-all',
    exposeMarshal: true,
    plyLimit: null,
  },
};
export const settings = (ruleset) =>
  typeof ruleset === 'string' ? RULESETS[ruleset] : { ...RULESETS['ligungi-0.26'], ...ruleset };
const LETTERS = 'MGLJSNRYFPCAKT';
const FORMATS = {
  intro: { height: 2, marshalStacks: false },
  beginner: { height: 2, marshalStacks: false },
  intermediate: { height: 2, marshalStacks: true },
  advanced: { height: 3, marshalStacks: true },
};
const HAND = { M: 1, G: 1, L: 1, J: 2, S: 2, N: 3, R: 2, Y: 2, F: 2, P: 4, C: 1, A: 2, K: 1, T: 1 };
const STARTS = {
  intro: { board: '3lmg3/1y2n2y1/p1fspsf1p/9/9/9/P1FSPSF1P/1Y2N2Y1/3GML3', hand: { J: 2, N: 2, R: 2, P: 1 } },
  beginner: {
    board: '3lmg3/1ra1n1ay1/p1fspsf1p/9/9/9/P1FSPSF1P/1YA1N1AR1/3GML3',
    hand: { J: 2, N: 2, R: 1, Y: 1, P: 1 },
  },
  intermediate: { board: '9/9/9/9/9/9/9/9/9', hand: HAND, isDraft: true },
  advanced: { board: '9/9/9/9/9/9/9/9/9', hand: HAND, isDraft: true },
};
/** The start of a format, as in section 6.3. */
export function startOf(format) {
  const { board, hand, isDraft = false } = STARTS[format];
  return {
    board,
    hands: { white: hand, black: hand },
    turn: 'white',
    drafting: { white: isDraft, black: isDraft },
    firstPlayer: 'white',
  };
}
const other = (c) => (c === 'white' ? 'black' : 'white');
const colour = (p) => (p === p.toUpperCase() ? 'white' : 'black');
const inColour = (letter, c) => (c === 'white' ? letter.toUpperCase() : letter.toLowerCase());
const square = (file, rank) => 'abcdefghi'[file] + (rank + 1);
const at = (s) => ['abcdefghi'.indexOf(s[0]), Number(s[1]) - 1];

/** cells[rank][file] is the tower as a text, bottom first. */
export function parseBoard(text) {
  const cells = Array.from({ length: 9 }, () => Array(9).fill(''));
  text.split('/').forEach((row, i) => {
    let file = 0;
    for (const m of row.matchAll(/\(([A-Za-z]+)\)|([A-Za-z])|(\d)/g)) {
      if (m[3]) file += Number(m[3]);
      else cells[8 - i][file++] = m[1] ?? m[2];
    }
    if (file !== 9) throw new Error(`rank ${9 - i} has ${file} files: ${row}`);
  });
  return cells;
}
export function showBoard(cells) {
  return [8, 7, 6, 5, 4, 3, 2, 1, 0]
    .map((rank) => {
      let text = '';
      let empty = 0;
      for (const tower of cells[rank]) {
        if (!tower) {
          empty++;
          continue;
        }
        text += (empty || '') + (tower.length > 1 ? `(${tower})` : tower);
        empty = 0;
      }
      return text + (empty || '');
    })
    .join('/');
}
// Where a piece goes, seen from its player: [sideways, forward].
const STEPS = { n: [0, 1], s: [0, -1], e: [1, 0], w: [-1, 0], ne: [1, 1], nw: [-1, 1], se: [1, -1], sw: [-1, -1] };
/** Each of these directions, and how far on the first tier. It is one more on each tier above. */
const slide = (directions, range) => directions.split(' ').map((name) => [STEPS[name], range]);
const FAR = 99;
const SLIDES = {
  M: slide('n s e w ne nw se sw', 1),
  G: [...slide('n s e w', FAR), ...slide('ne nw se sw', 1)],
  L: [...slide('ne nw se sw', FAR), ...slide('n s e w', 1)],
  J: slide('n ne nw e w s', 1),
  S: slide('n ne nw s', 1),
  N: [...slide('n', 2), ...slide('ne nw s', 1)],
  R: [...slide('n s', 2), ...slide('e w', 1)],
  Y: slide('ne nw se sw', 2),
  F: slide('n e w se sw', 1),
  P: slide('n s', 1),
  T: slide('ne nw s', 1),
  C: slide('e w s', 1),
  K: slide('se sw', 1),
  A: slide('s', 1),
};
/** Straight ahead they jump that far on the first tier, and one farther too on each tier above. */
const JUMPS_FROM = { C: 3, K: 2, A: 2 };
/** The squares that the shots of an Archer cross, to one side, on each tier. On the third nothing is too tall. */
const crossedToThe = (side) => [[STEPS.n, [side, 1]], [STEPS.n, [side, 1], [side, 2], [2 * side, 2]], []];

class Game {
  constructor(format, ruleset, position) {
    this.rules = settings(ruleset);
    this.format = FORMATS[format];
    const s = position.start ?? startOf(format);
    this.cells = parseBoard(s.board);
    this.hands = { white: { ...s.hands.white }, black: { ...s.hands.black } };
    this.turn = s.turn;
    this.drafting = s.drafting ? { ...s.drafting } : { white: false, black: false };
    this.first = s.firstPlayer ?? 'white';
    this.ply = s.ply ?? 0;
    this.taken = null;
    this.seen = new Map();
    this.count();
    for (const move of position.moves) {
      if (this.status().over || !this.legal().includes(move)) throw new Error(`illegalMove ${move}`);
      this.play(move);
    }
  }
  get inDraft() {
    return this.drafting.white || this.drafting.black;
  }
  key() {
    return `${showBoard(this.cells)} ${this.turn} ${[...LETTERS].map((l) => `${this.hands.white[l] ?? 0}${this.hands.black[l] ?? 0}`).join('')}`;
  }
  count() {
    if (!this.inDraft) this.seen.set(this.key(), (this.seen.get(this.key()) ?? 0) + 1);
  }
  inHand(c) {
    return Object.values(this.hands[c]).reduce((a, b) => a + b, 0);
  }
  *towers() {
    for (let rank = 0; rank < 9; rank++)
      for (let file = 0; file < 9; file++) if (this.cells[rank][file]) yield [file, rank, this.cells[rank][file]];
  }
  reach(file, rank) {
    const tower = this.cells[rank][file];
    const tier = tower.length;
    const piece = tower.at(-1);
    const letter = piece.toUpperCase();
    const ahead = colour(piece) === 'white' ? 1 : -1;
    const out = new Map();
    const from = (dx, dy) => {
      const x = file + dx * ahead;
      const y = rank + dy * ahead;
      return x < 0 || x > 8 || y < 0 || y > 8 ? null : [x, y];
    };
    const height = (q) => (q ? this.cells[q[1]][q[0]].length : 0);
    const add = (q) => out.set(q.join(), q);
    for (const [[dx, dy], range] of SLIDES[letter])
      for (let k = 1; k <= Math.min(8, range + tier - 1); k++) {
        const q = from(dx * k, dy * k);
        if (!q) break;
        add(q);
        if (height(q)) break;
      }
    const low = (path) => path.every(([dx, dy]) => height(from(dx, dy)) <= tier);
    if (JUMPS_FROM[letter])
      for (let k = JUMPS_FROM[letter]; k <= JUMPS_FROM[letter] + tier - 1; k++) {
        const q = from(0, k);
        if (q && low(Array.from({ length: k - 1 }, (_, i) => [0, i + 1]))) add(q);
      }
    if (letter === 'A')
      for (let k = 1; k <= tier; k++)
        for (const side of [1, -1]) {
          const q = from(side * k, k + 1);
          if (q && low(crossedToThe(side)[k - 1])) add(q);
        }
    return [...out.values()];
  }
  attacked(c) {
    const marshal = [...this.towers()].find(([, , t]) => t.at(-1) === inColour('M', c));
    if (!marshal) return false;
    return [...this.towers()].some(
      ([f, r, t]) =>
        colour(t.at(-1)) !== c &&
        t.length >= marshal[2].length &&
        this.reach(f, r).some(([x, y]) => x === marshal[0] && y === marshal[1]),
    );
  }
  /** Which tiers a Tactician of colour c may turn in this tower, as "^12". */
  betrayals(tower, c, hand) {
    const enemies = [...tower].flatMap((p, i) => (colour(p) === c ? [] : [i]));
    const subsets = [];
    for (let bits = 1; bits < 1 << enemies.length; bits++) subsets.push(enemies.filter((_, i) => bits & (1 << i)));
    const matched = (set) => {
      const need = {};
      for (const i of set) {
        const l = tower[i].toUpperCase();
        need[l] = (need[l] ?? 0) + 1;
      }
      return Object.entries(need).every(([l, n]) => (hand[l] ?? 0) >= n);
    };
    const allowed = {
      all: (set) => set.length === enemies.length,
      any: () => true,
      'any-if-all': () => matched(enemies),
    }[this.rules.betrayal];
    return subsets.filter((set) => allowed(set) && matched(set)).map((set) => `^${set.map((i) => i + 1).join('')}`);
  }
  drops() {
    const c = this.turn;
    const hand = this.hands[c];
    const draft = this.inDraft;
    const says = this.rules.draftEnd !== 'all-placed' && this.rules.draftDone;
    const out = [];
    const fromHome = (rank) => (c === 'white' ? rank : 8 - rank);
    const limit = draft
      ? 2
      : Math.max(-1, ...[...this.towers()].filter(([, , t]) => colour(t.at(-1)) === c).map(([, r]) => fromHome(r)));
    for (const letter of LETTERS)
      if (hand[letter] && !(draft && hand.M && letter !== 'M'))
        for (let rank = 0; rank < 9; rank++)
          for (let file = 0; file < 9; file++) {
            const tower = this.cells[rank][file];
            const top = tower.at(-1);
            if (
              fromHome(rank) > limit ||
              (tower && (colour(top) !== c || top.toUpperCase() === 'M' || tower.length >= this.format.height))
            )
              continue;
            const move = `${letter}*${square(file, rank)}`;
            out.push(move);
            if (letter === 'T' && !draft)
              out.push(...this.betrayals(tower, c, { ...hand, T: hand.T - 1 }).map((b) => move + b));
            if (draft && says === 'with-placement' && this.inHand(c) > 1) out.push(`${move}!`);
          }
    if (draft && says === 'own-turn' && !hand.M) out.push('done');
    return out;
  }
  /** The moves before the question whether they expose the Marshal. */
  moves() {
    const c = this.turn;
    const out = this.drops();
    if (this.inDraft) return out;
    for (const [f, r, tower] of this.towers())
      if (colour(tower.at(-1)) === c)
        for (const [x, y] of this.reach(f, r)) {
          const letter = tower.at(-1).toUpperCase();
          const there = this.cells[y][x];
          const move = square(f, r) + square(x, y);
          if (!there) {
            out.push(move);
            continue;
          }
          if (there.length > tower.length) continue;
          if (colour(there.at(-1)) !== c) out.push(`${move}x`);
          if (
            there.at(-1).toUpperCase() === 'M' ||
            there.length >= this.format.height ||
            (letter === 'M' && !this.format.marshalStacks)
          )
            continue;
          out.push(`${move}=`);
          if (letter === 'T') out.push(...this.betrayals(there, c, this.hands[c]).map((b) => `${move}=${b}`));
        }
    return out;
  }
  legal() {
    const all = this.moves();
    return (this.inDraft || this.rules.exposeMarshal ? all : all.filter((m) => this.keepsSafe(m))).sort();
  }
  keepsSafe(move) {
    const c = this.turn;
    const saved = [this.cells, this.hands, this.taken];
    this.cells = this.cells.map((r) => [...r]);
    this.hands = { white: { ...this.hands.white }, black: { ...this.hands.black } };
    this.put(move);
    const safe = this.taken !== null || !this.attacked(c);
    [this.cells, this.hands, this.taken] = saved;
    return safe;
  }
  spend(c, letter) {
    if (!--this.hands[c][letter]) delete this.hands[c][letter];
  }
  put(move) {
    const c = this.turn;
    const m = /^(?:([A-Z])\*(..)|(..)(..))([x=]?)(?:\^(\d+))?(!?)$/.exec(move);
    const [file, rank] = at(m[2] ?? m[4]);
    let piece;
    if (m[1]) {
      piece = inColour(m[1], c);
      this.spend(c, m[1]);
    } else {
      const [f, r] = at(m[3]);
      piece = this.cells[r][f].at(-1);
      this.cells[r][f] = this.cells[r][f].slice(0, -1);
    }
    let tower = [...this.cells[rank][file]];
    if (m[5] === 'x') {
      if (tower.includes(inColour('M', other(c)))) this.taken = other(c);
      tower = tower.filter((p) => colour(p) === c);
    }
    if (m[6])
      tower = tower.map((p, i) => {
        if (!m[6].includes(i + 1)) return p;
        this.spend(c, p.toUpperCase());
        return inColour(p, c);
      });
    this.cells[rank][file] = tower.join('') + piece;
    return m[7] === '!';
  }
  play(move) {
    const c = this.turn;
    const o = other(c);
    const draft = this.inDraft;
    const done = move === 'done' || this.put(move);
    this.ply++;
    if (!draft) {
      this.turn = o;
      this.count();
      return;
    }
    if (done || this.inHand(c) === 0) this.drafting[c] = false;
    const second = other(this.first);
    const over = this.rules.draftEnd === 'second-player-done' ? !this.drafting[second] : !this.inDraft;
    if (!over) {
      this.turn = this.drafting[o] ? o : c;
      return;
    }
    // The other was done before this move, or is still placing and so counts as done last.
    const firstDone = this.drafting[o] ? c : o;
    this.drafting = { white: false, black: false };
    this.turn = {
      'first-player': this.first,
      'second-player': second,
      'first-done': firstDone,
      'last-done': other(firstDone),
    }[this.rules.firstMove];
    this.count();
  }
  status() {
    const o = other(this.turn);
    const over = (winner, reason) => ({ over: true, winner, reason });
    if (this.taken) return over(other(this.taken), 'marshal-captured');
    if (this.rules.plyLimit !== null && this.ply >= this.rules.plyLimit) return over(null, 'ply-limit');
    if (this.inDraft) return { over: false };
    if (!this.moves().some((m) => this.keepsSafe(m))) return over(o, this.attacked(this.turn) ? 'mate' : 'stalemate');
    if (this.seen.get(this.key()) >= 4) return over(null, 'repetition');
    const left = [...this.towers()];
    if (
      left.length === 2 &&
      left.every(([, , t]) => t.toUpperCase() === 'M') &&
      !this.inHand('white') &&
      !this.inHand('black') &&
      Math.max(Math.abs(left[0][0] - left[1][0]), Math.abs(left[0][1] - left[1][1])) > 1
    )
      return over(null, 'insufficient-material');
    return { over: false };
  }
}
export function legalMoves({ format, ruleset }, position) {
  const game = new Game(format, ruleset, position);
  const status = game.status();
  return status.over ? { moves: [], status } : { moves: game.legal(), turn: game.turn, status };
}
