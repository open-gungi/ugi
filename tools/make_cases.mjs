// Makes conformance/cases.json: positions with their complete lists of legal moves, on which several rules engines agree.
//
//   node tools/make_cases.mjs [--check] [--ligungi DIR] [--komugi DIR] [--gungijs DIR]
//
// reference.mjs answers for everything. The other engines are asked where they play the rules of a case (engines.mjs), and
// have to say the same. DIR is where one of them is. The file was made with these versions, on Node 24:
//
//   --ligungi   a checkout of https://github.com/beater-studios/ligungi, v0.26.1
//   --komugi    a checkout of https://github.com/chessai/komugi, engine-v0.4.0
//   --gungijs   the unpacked npm package gungi.js, 3.6.1
//
// To write the file it takes all of them. With --check nothing is written: the file has to be what would be written. Then
// an engine may be missing, and what the file says of it in `checkedWith` is not looked at.
import { readFileSync, writeFileSync } from 'node:fs';
import { parseArgs } from 'node:util';
import { loadEngine } from './engines.mjs';
import { legalMoves, parseBoard, RULESETS, showBoard, startOf } from './reference.mjs';

const OUT = new URL('../conformance/cases.json', import.meta.url);
const text = { type: 'string' };
const { values: args } = parseArgs({
  options: { check: { type: 'boolean' }, ligungi: text, komugi: text, gungijs: text },
});
const FOLDERS = { ligungi: args.ligungi, komugi: args.komugi, 'gungi.js': args.gungijs };
const missing = Object.keys(FOLDERS).filter((name) => !FOLDERS[name]);
if (missing.length && !args.check) {
  console.error(`To write the cases it takes ${missing.join(', ')} too. See the top of this file.`);
  process.exit(2);
}
const reference = ({ rules, position }) => legalMoves(rules, position);
const engines = { reference };
for (const [name, folder] of Object.entries(FOLDERS)) if (folder) engines[name] = await loadEngine(name, folder);

// ---- the cases
const none = { white: {}, black: {} };
const play = (board, turn = 'white', hands = none) => ({ board, hands, turn });
const custom = (over, format = 'advanced') => ({ format, ruleset: over });
const lig = { format: 'advanced', ruleset: 'ligungi-0.26' };
const gjs = { format: 'advanced', ruleset: 'gungijs-3.6' };
const W3 = ['e1d1', 'd1d2', 'd2e1'];
const B2 = ['e9d9', 'd9e9'];
const TRIANGLE = Array.from({ length: 17 }, (_, i) => (i % 2 ? B2[((i - 1) / 2) % 2] : W3[(i / 2) % 3]));
const SHUFFLE = ['e1d1', 'e9d9', 'd1e1', 'd9e9'];
/**
 * A board on which all 14 kinds of White's pieces stand on top at the given tier and can move, made of no more pieces than a
 * game has. Some capture, but neither player can take the Marshal.
 */
function crowd(tier) {
  const kinds = Object.entries(startOf('advanced').hands.white);
  for (let seed = 1; seed < 20000; seed++) {
    let state = seed * 7919 + tier;
    const random = (below) => {
      state = (Math.imul(state ^ (state >>> 15), 1 | state) + 0x6d2b79f5) | 0;
      return ((state ^ (state >>> 13)) >>> 0) % below;
    };
    // Of White's pieces one of each kind is left out, for the tops.
    const pool = [];
    for (const [letter, count] of kinds)
      if (letter !== 'M') {
        for (let i = 1; i < count; i++) pool.push(letter);
        for (let i = 0; i < count; i++) pool.push(letter.toLowerCase());
      }
    const draw = () => pool.splice(random(pool.length), 1)[0];
    const squares = Array.from({ length: 81 }, () => '');
    const free = () => {
      let square = random(81);
      while (squares[square]) square = random(81);
      return square;
    };
    for (const [top] of kinds) {
      let below = '';
      for (let i = 1; i < tier; i++) below += draw();
      squares[free()] = below + top;
    }
    squares[free()] = 'm';
    for (let i = 0; i < 6 && pool.length; i++) squares[free()] = draw();
    for (let i = 0; i < 2 && pool.length > 1; i++) squares[free()] = draw() + draw();

    const board = showBoard(Array.from({ length: 9 }, (_, i) => squares.slice((8 - i) * 9, (8 - i) * 9 + 9)));
    const top = (square) => squares[(9 - Number(square[1])) * 9 + 'abcdefghi'.indexOf(square[0])].at(-1);
    const [white, black] = ['white', 'black'].map((turn) =>
      reference({ rules: lig, position: { start: play(board, turn), moves: [] } }),
    );
    if (white.status.over || black.status.over) continue;
    const taken = ({ moves }) => moves.filter((move) => move.endsWith('x')).map((move) => top(move.slice(2)));
    const allMove = new Set(white.moves.map(top)).size === kinds.length;
    if (allMove && taken(white).length && !taken(white).includes('m') && !taken(black).includes('M')) return board;
  }
  throw new Error(`no board for tier ${tier}`);
}

/** The board turned round, with the colours changed: what White had, Black has. */
function turned(board) {
  const swap = (letter) => (letter === letter.toUpperCase() ? letter.toLowerCase() : letter.toUpperCase());
  const cells = parseBoard(board).map((rank) => rank.map((tower) => [...tower].map(swap).join('')));
  return showBoard(cells.map((rank) => rank.toReversed()).toReversed());
}

const HANDS = [...SHUFFLE, ...SHUFFLE, 'P*a1', 'a5a1x', 'e1e2', 'a1a3', 'e2e1', 'a3a5'];
const draftSix = ['M*e1', 'M*e9', 'P*e3', 'P*e7'];
const CASES = [
  ['start-intro', 'The fixed start of the intro format.', { format: 'intro', ruleset: 'ligungi-0.26' }, { moves: [] }],
  [
    'start-beginner',
    'The fixed start of the beginner format.',
    { format: 'beginner', ruleset: 'ligungi-0.26' },
    { moves: [] },
  ],
  [
    'start-intermediate',
    'A draft begins with the Marshal.',
    { format: 'intermediate', ruleset: 'ligungi-0.26' },
    { moves: [] },
  ],
  ['start-advanced', 'A draft begins with the Marshal.', lig, { moves: [] }],
  [
    'start-advanced-gungijs',
    'With draftDone with-placement, even the Marshal can be the last piece.',
    gjs,
    { moves: [] },
  ],
  ['draft-done-offered', 'Once the Marshal stands, "done" is a turn of its own.', lig, { moves: ['M*e1', 'M*e9'] }],
  ['draft-first-done', 'White is done; Black goes on placing alone.', lig, { moves: [...draftSix, 'done'] }],
  [
    'draft-second-done',
    'Black, the second player, is done: that ends the draft for both, and White moves.',
    lig,
    { moves: [...draftSix, 'P*d3', 'done'] },
  ],
  [
    'draft-both-done',
    'draftEnd both-done: White goes on after Black is done.',
    custom({ draftEnd: 'both-done' }),
    { moves: [...draftSix, 'P*d3', 'done'] },
  ],
  [
    'draft-with-placement',
    'draftDone with-placement: every placement also with "!", and no "done".',
    gjs,
    { moves: ['M*e1', 'M*e9'] },
  ],
  [
    'draft-with-placement-last-piece',
    'The last piece in hand has no "!".',
    gjs,
    {
      start: {
        board: '4m4/9/9/9/9/9/9/9/4M4',
        hands: { white: { P: 1 }, black: { P: 2 } },
        turn: 'white',
        drafting: { white: true, black: true },
      },
      moves: [],
    },
  ],
  [
    'draft-with-placement-ends',
    'Black ends the draft together with its second piece.',
    gjs,
    { moves: ['M*e1', 'M*e9', 'P*e3', 'P*e7!'] },
  ],
  [
    'draft-second-player-moves',
    'firstMove second-player: Black makes the first move after the draft.',
    custom({ firstMove: 'second-player' }),
    { moves: [...draftSix, 'P*d3', 'done'] },
  ],
  [
    'betrayal-all',
    'The Tactician on e4 may land on a tower of two enemies; the hand holds only one of the two pieces: no betrayal.',
    lig,
    { start: play('4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-all-both',
    'The same with both pieces in hand: both turn, or none.',
    lig,
    { start: play('4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1, R: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-any-if-all',
    'The same position under gungijs: any of them may turn.',
    gjs,
    { start: play('4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1, R: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-any-if-all-one-missing',
    'Only one of the two is in hand: under gungijs neither may turn.',
    gjs,
    { start: play('4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-any',
    'Under `any` that one may turn.',
    custom({ betrayal: 'any' }),
    { start: play('4m4/9/9/9/3(rp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-any-of-two-alike',
    'Two Soldiers and one in hand: under `any` either may turn, not both.',
    custom({ betrayal: 'any' }),
    { start: play('4m4/9/9/9/3(pp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-two-alike-gungijs',
    'Two Soldiers and two in hand under gungijs.',
    gjs,
    { start: play('4m4/9/9/9/3(pp)5/4(NT)4/9/9/4M4', 'white', { white: { P: 2 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-of-a-tactician',
    'The dropped Tactician is no longer in hand, so it cannot match the enemy Tactician.',
    lig,
    { start: play('4m4/9/9/9/3(tN)5/9/9/9/4M4', 'white', { white: { T: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-under-an-own-piece',
    'A Tactician that moves onto an own tower may betray the enemy below.',
    lig,
    { start: play('4m4/9/9/9/3(pN)5/4(NT)4/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'drop-not-on-enemies',
    'A Tactician is not dropped on an enemy tower, although one stands in the drop zone.',
    lig,
    { start: play('4m4/9/9/4P4/9/3(np)5/9/9/4M4', 'white', { white: { T: 1, N: 1, P: 1 }, black: {} }), moves: [] },
  ],
  [
    'drop-zone-covered',
    'The Soldier on e6 is covered and does not count: drops only on the first rank.',
    lig,
    { start: play('4m4/9/9/4(Pn)4/9/9/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'drop-zone',
    'The same with the Soldier on top: drops up to the sixth rank.',
    lig,
    { start: play('4m4/9/9/4(nP)4/9/9/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'archer-far-diagonal',
    'An Archer on the second tier, a tower of three on the straight line to its far diagonal target.',
    lig,
    { start: play('4m4/9/9/9/4(nnp)4/9/2(PA)6/9/4M4'), moves: [] },
  ],
  [
    'archer-first-tier',
    'Archers on the first tier: a tower of two straight ahead blocks all three shots, one ahead and to the right only that shot.',
    lig,
    { start: play('4m4/9/9/9/9/2(nn)4(pp)1/2A3A2/9/4M4'), moves: [] },
  ],
  [
    'archer-third-tier',
    'On the third tier nothing blocks an Archer.',
    lig,
    { start: play('4m4/9/9/9/4(nnp)4/3(yyr)(ssf)(jjp)3/4(PNA)4/9/4M4'), moves: [] },
  ],
  [
    'jump-blocked',
    'Towers of three stop the Cannon, the Musketeer and the Archer, one of two does not stop the Archer on the second tier.',
    lig,
    { start: play('4m4/9/9/9/1(nnp)5(yyr)1/1(PC)2(np)2(JK)1/4(FA)4/9/4M4'), moves: [] },
  ],
  [
    'expose-false',
    'The Fortress on e2 shields the Marshal from the General: it may not leave the file.',
    lig,
    { start: play('4m4/9/4g4/9/9/9/9/4F4/4M4'), moves: [] },
  ],
  [
    'expose-true',
    'The same position under gungijs: it may, at its own risk.',
    gjs,
    { start: play('4m4/9/4g4/9/9/9/9/4F4/4M4'), moves: [] },
  ],
  ['over-mate', 'White is mated.', lig, { start: play('4m4/9/9/9/1g7/9/p1l6/9/M8'), moves: [] }],
  [
    'over-no-move-loss',
    'White is not attacked and has no move that keeps the Marshal safe: a loss under ligungi.',
    lig,
    { start: play('4m4/9/9/9/1g7/9/p8/9/M8'), moves: [] },
  ],
  [
    'over-no-move-loss-gungijs',
    'The same under gungijs, although there are moves that expose the Marshal.',
    gjs,
    { start: play('4m4/9/9/9/1g7/9/p8/9/M8'), moves: [] },
  ],
  [
    'over-marshal-taken',
    'White takes the Marshal, although its own stands attacked.',
    lig,
    { start: play('4m4/4G4/9/9/9/9/9/4g4/4M4'), moves: ['e8e9x'] },
  ],
  [
    'over-material',
    'Two Marshals that do not touch, and empty hands.',
    lig,
    { start: play('4m4/4P4/9/9/9/9/9/4p4/4M4'), moves: ['e1e2x', 'e9e8x'] },
  ],
  [
    'over-repetition',
    'The same position for the fourth time.',
    lig,
    {
      start: play('4m4/9/9/9/9/9/9/P8/4M4'),
      moves: Array.from({ length: 3 }, () => ['e1d1', 'e9d9', 'd1e1', 'd9e9']).flat(),
    },
  ],
  ...[
    ['ligungi', lig],
    ['gungijs', gjs],
  ].map(([n, r]) => [
    `not-over-marshal-can-be-taken-${n}`,
    'White is attacked, and nothing helps but to take the other Marshal: the game goes on.',
    r,
    { start: play('4m4/9/9/9/1g2G4/9/p1l6/9/M8'), moves: [] },
  ]),
  [
    'over-ply-limit',
    'The fourth move reaches the limit of four.',
    custom({ plyLimit: 4 }),
    { start: play('4m4/9/9/9/9/9/9/P8/4M4'), moves: ['e1d1', 'e9d9', 'd1e1', 'd9e9'] },
  ],
  [
    'over-ply-limit-start',
    'Moves before the start count for the limit.',
    custom({ plyLimit: 100 }),
    { start: { ...play('4m4/9/9/9/9/9/9/P8/4M4'), ply: 99 }, moves: ['e1d1'] },
  ],
  [
    'ply-limit-not-yet',
    'One move less.',
    custom({ plyLimit: 100 }),
    { start: { ...play('4m4/9/9/9/9/9/9/P8/4M4'), ply: 98 }, moves: ['e1d1'] },
  ],
  [
    'repetition-after-draft',
    'The position before the two "done" does not count: the same board after 8 moves of play is its third time.',
    lig,
    { moves: ['M*e1', 'M*e9', 'done', 'done', ...SHUFFLE, ...SHUFFLE] },
  ],
  [
    'over-repetition-after-draft',
    'After 12 it is the fourth.',
    lig,
    { moves: ['M*e1', 'M*e9', 'done', 'done', ...SHUFFLE, ...SHUFFLE, ...SHUFFLE] },
  ],
  [
    'betrayal-drop',
    'A Tactician dropped on an own tower with an enemy below may betray it.',
    lig,
    { start: play('4m4/9/9/9/3(pN)5/9/9/9/4M4', 'white', { white: { P: 1, T: 1 }, black: {} }), moves: [] },
  ],
  [
    'betrayal-after',
    "After it, the enemy Soldier is White's and the hand is empty.",
    lig,
    {
      start: play('4m4/9/9/9/3(pN)5/9/9/9/4M4', 'white', { white: { P: 1, T: 1 }, black: {} }),
      moves: ['T*d5^1', 'e9e8'],
    },
  ],
  [
    'capture-mixed-tower',
    'Taking a tower removes the enemy pieces in it; the own piece below stays, and the Lancer moves from the second tier.',
    lig,
    { start: play('4m4/9/9/9/3(Pr)5/3(FN)5/9/9/4M4'), moves: ['d4d5x', 'e9e8'] },
  ],
  ...[1, 2, 3].flatMap((tier) =>
    [
      ['ligungi', lig, 'white'],
      ['gungijs', gjs, 'white'],
      ['black', lig, 'black'],
    ].map(([n, r, turn]) => [
      `pieces-tier-${tier}-${n}`,
      `Every kind of piece on tier ${tier}, ${turn} to move.`,
      r,
      { start: play(turn === 'white' ? crowd(tier) : turned(crowd(tier)), turn), moves: [] },
    ]),
  ),
  [
    'repetition-player-to-move',
    'The same board for the fourth time, but not always with the same player to move: the game goes on.',
    lig,
    { start: play('4m4/9/9/9/9/9/9/P8/4M4'), moves: TRIANGLE },
  ],
  [
    'repetition-hands',
    'The fourth time with this board and this player to move, but the Soldier has left the hand by now: the game goes on.',
    lig,
    { start: play('4m4/9/9/9/g8/9/9/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: HANDS },
  ],
  [
    'marshals-touch',
    'Two Marshals that touch are no draw: the player to move takes.',
    lig,
    { start: play('9/9/9/4m4/4M4/9/9/9/9'), moves: [] },
  ],
  [
    'intermediate-height',
    'Towers have at most two pieces in the intermediate format.',
    { format: 'intermediate', ruleset: 'ligungi-0.26' },
    { start: play('4m4/9/9/9/3(pN)5/3(NS)5/3P5/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'draft-all-placed',
    'draftEnd all-placed: nobody can say "done".',
    custom({ draftEnd: 'all-placed' }),
    { moves: draftSix },
  ],
  [
    'draft-all-placed-ends',
    'The last piece ends it.',
    custom({ draftEnd: 'all-placed' }),
    {
      start: {
        board: 'p3m4/9/9/9/9/9/9/9/4M4',
        hands: { white: { P: 1 }, black: {} },
        turn: 'white',
        drafting: { white: true, black: false },
      },
      moves: ['P*a1'],
    },
  ],
  [
    'draft-first-done-moves',
    'firstMove first-done: White was done first.',
    custom({ firstMove: 'first-done', draftEnd: 'both-done' }),
    { moves: [...draftSix, 'done', 'P*d7', 'done'] },
  ],
  [
    'draft-last-done-moves',
    'firstMove last-done, the same moves: Black.',
    custom({ firstMove: 'last-done', draftEnd: 'both-done' }),
    { moves: [...draftSix, 'done', 'P*d7', 'done'] },
  ],
  [
    'draft-cut-short-last-done',
    'Black ends the draft while White was placing: White counts as done last.',
    custom({ firstMove: 'last-done' }),
    { moves: [...draftSix, 'P*d3', 'done'] },
  ],
  [
    'draft-black-first',
    'Black is the first player here, so White, the second, ends the draft.',
    lig,
    {
      start: {
        board: '4m4/9/9/9/9/9/9/9/4M4',
        hands: { white: { P: 2 }, black: { P: 2 } },
        turn: 'black',
        drafting: { white: true, black: true },
        firstPlayer: 'black',
      },
      moves: ['P*a7', 'done'],
    },
  ],
  [
    'intermediate-marshal-stacks',
    'The Marshal climbs onto a tower in the intermediate format.',
    { format: 'intermediate', ruleset: 'ligungi-0.26' },
    { start: play('4m4/9/9/9/9/9/9/3Pp4/4M4'), moves: [] },
  ],
  [
    'beginner-marshal-does-not-stack',
    'The same in the beginner format: it only takes.',
    { format: 'beginner', ruleset: 'ligungi-0.26' },
    { start: play('4m4/9/9/9/9/9/9/3Pp4/4M4'), moves: [] },
  ],
  [
    'intro-height',
    'Towers have at most two pieces in the intro format.',
    { format: 'intro', ruleset: 'ligungi-0.26' },
    { start: play('4m4/9/9/9/3(pN)5/3(NS)5/3P5/9/4M4', 'white', { white: { P: 1 }, black: {} }), moves: [] },
  ],
  [
    'ply-limit-in-the-draft',
    'The limit is reached before the draft is over.',
    custom({ plyLimit: 3 }),
    { moves: ['M*e1', 'M*e9', 'P*e3'] },
  ],
  [
    'ply-limit-and-mate',
    'The move that mates reaches the limit: a draw.',
    custom({ plyLimit: 1 }),
    { start: play('4m4/9/9/9/1g7/2l6/p8/9/M8', 'black'), moves: ['c4c3'] },
  ],
  [
    'mate-before-the-limit',
    'The same move with the limit one later.',
    custom({ plyLimit: 2 }),
    { start: play('4m4/9/9/9/1g7/2l6/p8/9/M8', 'black'), moves: ['c4c3'] },
  ],
  [
    'ply-limit-and-marshal',
    'The move that takes the Marshal reaches the limit: a win.',
    custom({ plyLimit: 1 }),
    { start: play('4m4/4G4/9/9/9/9/9/9/4M4'), moves: ['e8e9x'] },
  ],
  [
    'done-is-a-ply',
    '"done" counts for the limit.',
    custom({ plyLimit: 4 }),
    { moves: ['M*e1', 'M*e9', 'done', 'done'] },
  ],
];

// ---- what the engines say
const file = args.check ? JSON.parse(readFileSync(OUT, 'utf8')) : null;
const problems = [];

/** What the file says that this engine, which is not here, has said. */
const wasCheckedWith = (name, id) => file.cases.find((found) => found.id === id)?.checkedWith.includes(name);

function ask(name, id, question) {
  try {
    const found = engines[name](question);
    if (!found) return null;
    const { moves, turn, status } = found;
    return status.over ? { moves, status } : { moves, turn, status };
  } catch (error) {
    problems.push(`${id}: ${name}: ${error.message}`);
    return null;
  }
}

function compare(id, name, a, b) {
  if (JSON.stringify(a) === JSON.stringify(b)) return;
  const only = (some, others) => some.moves.filter((move) => !others.moves.includes(move)).slice(0, 12);
  const ends = [a, b].map(({ turn, status }) => JSON.stringify({ turn, status })).join(' and ');
  problems.push(
    `${id}: reference and ${name} differ: only the first ${only(a, b)}; only the second ${only(b, a)}; ${ends}`,
  );
}

const cases = [];
for (const [id, about, rules, position] of CASES) {
  const result = ask('reference', id, { rules, position });
  if (!result) continue;
  const checkedWith = ['reference'];
  for (const name of Object.keys(FOLDERS)) {
    const other = engines[name] && ask(name, id, { rules, position });
    if (other) compare(id, name, result, other);
    if (engines[name] ? other : wasCheckedWith(name, id)) checkedWith.push(name);
  }
  cases.push({ id, about, rules, position, result, checkedWith });
}
const starts = Object.fromEntries(
  ['intro', 'beginner', 'intermediate', 'advanced'].map((name) => [name, startOf(name)]),
);
const made = `${JSON.stringify({ protocol: '0.1', starts, rulesets: RULESETS, cases }, null, 1)}\n`;
if (args.check && readFileSync(OUT, 'utf8') !== made)
  problems.push('conformance/cases.json is not what would be written');
if (problems.length) {
  console.error(problems.join('\n'));
  process.exit(1);
}
if (!args.check) writeFileSync(OUT, made);
const several = cases.filter(({ checkedWith }) => checkedWith.length > 1).length;
const asked = Object.keys(engines).join(', ');
console.log(`${cases.length} cases, ${several} of them checked with two engines or more; asked now: ${asked}`);
