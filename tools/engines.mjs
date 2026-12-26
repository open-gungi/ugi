// Other rules engines, asked for the legal moves of a UGI position. make_cases.mjs compares them with reference.mjs.
//
// Each function here loads one of them from a folder and gives a function that answers as reference.mjs does:
//   ({ rules, position }) -> { moves, turn, status }, or null where the engine does not play these rules
//
// A position without a `start` begins with the engine's own start of the format.
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseBoard, settings, showBoard, startOf } from './reference.mjs';

const load = (...path) => import(pathToFileURL(join(...path)).href);
const LETTERS = 'MGLJSNRYFPCAKT';
const COLOURS = ['white', 'black'];
const other = (colour) => (colour === 'white' ? 'black' : 'white');
const inColour = (letter, colour) => (colour === 'white' ? letter : letter.toLowerCase());
const isWhite = (letter) => letter === letter.toUpperCase();
const isDraft = (start) => start.drafting?.white || start.drafting?.black || false;

/** Plays the moves of a position. `legal` gives the moves of the engine by their text in UGI. */
function playAll(name, moves, legal, play) {
  for (const text of moves) {
    const found = legal().get(text);
    if (!found) throw new Error(`${name}: ${text} is not legal: ${[...legal().keys()].join(' ').slice(0, 300)}`);
    play(found);
  }
}

/** `end` is the winner and the reason, or null if the game goes on. */
function answer(legal, turn, end) {
  return { moves: end ? [] : [...legal.keys()].sort(), turn, status: end ? { over: true, ...end } : { over: false } };
}

// ---- ligungi: https://github.com/beater-studios/ligungi, a checkout

/** In the order of LETTERS. */
const ROLES = [
  'marshal',
  'general',
  'lieutenant',
  'major',
  'samurai',
  'lancer',
  'rider',
  'spy',
  'fortress',
  'soldier',
  'cannon',
  'archer',
  'musketeer',
  'tactician',
];
const roleOf = (letter) => ROLES[LETTERS.indexOf(letter.toUpperCase())];
const FIRST_MOVE = {
  'first-player': 'first',
  'second-player': 'second',
  'first-done': 'finishedFirst',
  'last-done': 'finishedLast',
};

async function ligungi(folder) {
  const L = await load(folder, 'packages/@ligungi/engine/src/index.ts');

  function begin(rules, start) {
    const s = settings(rules.ruleset);
    const options = {
      freeDraft: s.draftEnd === 'both-done',
      fullDraft: s.draftEnd === 'all-placed',
      doneWithLast: s.draftDone === 'with-placement',
      afterDraft: FIRST_MOVE[s.firstMove],
      partialBetrayal: s.betrayal === 'any',
    };
    const firstPlayer = start?.firstPlayer ?? 'white';
    const position = L.initialPosition(rules.format, firstPlayer, options);
    if (!start) {
      checkStart(rules.format, position);
      return position;
    }
    const piece = (letter) => ({ color: isWhite(letter) ? 'white' : 'black', role: roleOf(letter) });
    const board = parseBoard(start.board).flatMap((rank) => rank.map((tower) => [...tower].map(piece)));
    const hand = (colour) => Object.fromEntries(ROLES.map((role, i) => [role, start.hands[colour][LETTERS[i]] ?? 0]));
    const phase = isDraft(start) ? 'draft' : 'play';
    const draftDone = { white: !start.drafting?.white, black: !start.drafting?.black };
    return {
      ...position,
      board,
      hands: { white: hand('white'), black: hand('black') },
      turn: start.turn,
      phase,
      draftDone,
    };
  }

  function checkStart(format, { board, hands }) {
    const letter = ({ color, role }) => inColour(LETTERS[ROLES.indexOf(role)], color);
    const towers = board.map((tower) => tower.map(letter).join(''));
    const ranks = Array.from({ length: 9 }, (_, rank) => towers.slice(rank * 9, rank * 9 + 9));
    const start = startOf(format);
    const sameHands = COLOURS.every((colour) =>
      ROLES.every((role, i) => (hands[colour][role] ?? 0) === (start.hands[colour][LETTERS[i]] ?? 0)),
    );
    if (showBoard(ranks) !== start.board || !sameHands) throw new Error(`another start of ${format}`);
  }

  function ending(position, seen, legal) {
    if (position.phase !== 'play') return null;
    const winner = other(position.turn);
    if (!position.board.flat().some((p) => p.role === 'marshal' && p.color === position.turn))
      return { winner, reason: 'marshal-captured' };
    if ((seen.get(L.repetitionKey(position)) ?? 0) >= L.REPETITION_LIMIT) return { winner: null, reason: 'repetition' };
    if (L.isInsufficientMaterial(position)) return { winner: null, reason: 'insufficient-material' };
    if (legal.size === 0)
      return { winner, reason: L.isMarshalAttacked(position, position.turn) ? 'mate' : 'stalemate' };
    return null;
  }

  return ({ rules, position: { start, moves } }) => {
    const { exposeMarshal, plyLimit } = settings(rules.ruleset);
    if (exposeMarshal || plyLimit !== null) return null;
    let position = begin(rules, start);
    const seen = new Map();
    const count = () => {
      const key = position.phase === 'play' && L.repetitionKey(position);
      if (key) seen.set(key, (seen.get(key) ?? 0) + 1);
    };
    count();
    const legal = () => new Map(L.legalMoves(position).map((move) => [L.moveToString(move), move]));
    playAll('ligungi', moves, legal, (move) => {
      position = L.applyMove(position, move);
      count();
    });
    return answer(legal(), position.turn, ending(position, seen, legal()));
  };
}

// ---- gungi.js: https://github.com/jwyce/gungi.js, the unpacked package. Appendix B of ugi.md says how its notation differs.

const GUNGIJS = 'mgijwnrsfdcakt';
const KANJI = '帥大中小侍槍馬忍砦兵砲弓筒謀';
const MODES = ['intro', 'beginner', 'intermediate', 'advanced'];
const gungijsLetter = (letter) => {
  const found = GUNGIJS[LETTERS.indexOf(letter.toUpperCase())];
  return isWhite(letter) ? found.toUpperCase() : found;
};
/** The square of rank and file as gungi.js counts them, from 1. */
const squareOf = (rank, file) => 'abcdefghi'[9 - file] + (10 - rank);

/** The start of a position as gungi.js writes it. `own` has its own starts. */
function gungijsFen(start, format, own) {
  if (!start) return own[`${format.toUpperCase()}_POSITION`];
  const { board, hands, turn, drafting } = start;
  const towers = board
    .replace(/\((\w+)\)/g, (_, tower) => `|${[...tower].join(':')}|`)
    .replace(/[A-Za-z]/g, gungijsLetter);
  const hand = (colour) =>
    Object.entries(hands[colour])
      .map(([letter, count]) => gungijsLetter(inColour(letter, colour)) + count)
      .join('') || '-';
  const draft = COLOURS.map((colour) => (drafting?.[colour] ? colour[0] : '')).join('') || '-';
  return [towers, COLOURS.map(hand).join('/'), turn[0], MODES.indexOf(format), draft, 1].join(' ');
}

async function gungijs(folder) {
  const library = await load(folder, 'dist/index.js');
  return ({ rules, position: { start, moves } }) => {
    if (rules.ruleset !== 'gungijs-3.6') return null;
    const game = new library.Gungi(gungijsFen(start, rules.format, library));
    const turn = () => (game.turn() === 'w' ? 'white' : 'black');

    function written(move) {
      const san = move.san.replace(/[=#]+$/, '');
      const squares = [...san.matchAll(/\((\d)-(\d)-\d\)/g)].map(([, rank, file]) =>
        squareOf(Number(rank), Number(file)),
      );
      const tiers = move.captured?.map((piece) => Number(piece.square.split('-')[2] ?? piece.tier)).sort();
      const betrayed = san.includes('返') ? `^${tiers.join('')}` : '';
      if (san.startsWith('新')) {
        const isLast = game.hand(game.turn()).reduce((sum, { count }) => sum + count, 0) === 1;
        const done = game.inDraft() && san.endsWith('終') && !isLast ? '!' : '';
        return `${LETTERS[KANJI.indexOf(san[1])]}*${squares[0]}${betrayed}${done}`;
      }
      const stacks = san.includes('付') || san.includes('返') ? '=' : '';
      return squares.join('') + (san.includes('取') ? 'x' : stacks) + betrayed;
    }

    function ending() {
      const winner = other(turn());
      if (!game.isGameOver()) return null;
      if (game.isCheckmate()) return { winner, reason: 'mate' };
      if (game.isStalemate()) return { winner, reason: 'stalemate' };
      if (game.isFourfoldRepetition()) return { winner: null, reason: 'repetition' };
      if (game.isInsufficientMaterial()) return { winner: null, reason: 'insufficient-material' };
      return { winner, reason: 'marshal-captured' };
    }

    const legal = () => new Map(game.moves({ verbose: true }).map((move) => [written(move), move]));
    playAll('gungi.js', moves, legal, (move) => game.move(move.san));
    return answer(legal(), turn(), ending());
  };
}

// ---- Komugi: https://github.com/chessai/komugi, a checkout. It began as a port of gungi.js and has its notation.

async function komugi(folder) {
  const source = (name) => load(folder, 'packages/engine/src', name);
  const [K, { Game }, { boardFromFen }, { generateRecords }, { RepetitionRule }, { toRulesConfig }, T] =
    await Promise.all(
      ['constants.ts', 'game.ts', 'fen.ts', 'movegen.ts', 'repetition.ts', 'rules_config.ts', 'terminal.ts'].map(
        source,
      ),
    );

  function plays({ format, ruleset }, { start, moves }) {
    const s = settings(ruleset);
    if (
      s.betrayal !== 'all' ||
      s.plyLimit !== null ||
      s.firstMove !== 'first-player' ||
      (start?.firstPlayer ?? 'white') !== 'white'
    )
      return false;
    if (!isDraft(start ?? startOf(format))) return true;
    if (s.draftDone === 'with-placement') return s.draftEnd === 'second-player-done';
    // It has no turn for "done". Up to the first one the placements are the same.
    return moves.length < 4 && !moves.includes('done');
  }

  /** A move of Komugi is a list of numbers; its src/apply.ts says what stands where. */
  function written(game, [kind, piece, , fromRank, fromFile, , toRank, toFile, , isDone, betrayal]) {
    const to = squareOf(toRank + 1, toFile + 1);
    const tiers = [1, 2, 3].filter((tier) => betrayal & (1 << (tier - 1))).join('');
    const betrayed = tiers && `^${tiers}`;
    if (kind !== K.MT_ARATA) {
      const sign = { [K.MT_ROUTE]: '', [K.MT_CAPTURE]: 'x' }[kind] ?? '=';
      return `${squareOf(fromRank + 1, fromFile + 1)}${to}${sign}${kind === K.MT_BETRAY ? betrayed : ''}`;
    }
    const { hand, turn } = game.board;
    const isLast = hand.filter((_, i) => i % 2 === turn).reduce((sum, count) => sum + count, 0) === 1;
    return `${LETTERS[piece]}*${to}${betrayed}${isDone && !isLast ? '!' : ''}`;
  }

  function ending(game) {
    const { board, config } = game;
    const winner = board.turn ? 'white' : 'black';
    const count = game.repetitionCount();
    if (board.draftW || board.draftB || !T.isGameOver(board, count, config)) return null;
    if (T.isCheckmate(board, config)) return { winner, reason: 'mate' };
    if (T.isStalemate(board, config)) return { winner, reason: 'stalemate' };
    if (T.isRepetitionDraw(count)) return { winner: null, reason: 'repetition' };
    if (T.isInsufficientMaterial(board)) return { winner: null, reason: 'insufficient-material' };
    return { winner, reason: 'marshal-captured' };
  }

  return ({ rules, position }) => {
    if (!plays(rules, position)) return null;
    const { exposeMarshal, draftDone } = settings(rules.ruleset);
    const inDraft = isDraft(position.start ?? startOf(rules.format));
    const config = toRulesConfig({
      selfExposureFilter: !exposeMarshal,
      archerElbowBlocking: true,
      tacticianBetrayalMode: 'all-or-nothing',
      stalemateResult: 'loss-for-mover',
      marshalCaptureIsEscape: true,
      plyCap: null,
      repetitionKey: 'full',
    });
    const game = new Game(boardFromFen(gungijsFen(position.start, rules.format, K)), RepetitionRule.FULL, 1, config);
    const legal = () => {
      const mask = game.validMoves();
      const moves = generateRecords(game.board, config).filter(({ id }) => mask[id]);
      const byText = new Map(moves.map((move) => [written(game, move.struct), move]));
      if (inDraft && draftDone === 'own-turn') {
        for (const text of byText.keys()) if (text.endsWith('!')) byText.delete(text);
        if (position.moves.length >= 2) byText.set('done', null);
      }
      return byText;
    };
    playAll('Komugi', position.moves, legal, (move) => game.play(move.id));
    return answer(legal(), game.board.turn ? 'black' : 'white', ending(game));
  };
}

// ---- all of them

const ENGINES = {
  ligungi: { load: ligungi, file: 'packages/@ligungi/engine/src/index.ts' },
  komugi: { load: komugi, file: 'packages/engine/src/game.ts' },
  'gungi.js': { load: gungijs, file: 'dist/index.js' },
};

export function loadEngine(name, folder) {
  const engine = ENGINES[name];
  if (!existsSync(join(folder, engine.file))) throw new Error(`this is no ${name}: ${folder} has no ${engine.file}`);
  return engine.load(folder);
}
