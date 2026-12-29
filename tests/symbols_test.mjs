/* 수학 기호 변환(web/symbols.js) 테스트. 앱 폴더에서 실행해요.

   Node 18 이상:      node tests/symbols_test.mjs
   맥 (Node 없이도):  /System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc -m tests/symbols_test.mjs

   글 안의 | 는 커서 자리예요. */
let lib;
let equal;
if (typeof process !== 'undefined') {
  const { createRequire } = await import('node:module');
  equal = (await import('node:assert')).default.deepStrictEqual;
  lib = createRequire(import.meta.url)('../web/symbols.js');
} else { // 맥에 들어 있는 jsc
  load('web/symbols.js');
  lib = { convertSymbolAt, buildSymbolMap, DEFAULT_SYMBOLS };
  equal = (a, b) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error('값이 달라요'); };
}
const say = typeof console !== 'undefined' ? console.log : print;
const convert = lib.convertSymbolAt;
const BASIC = lib.DEFAULT_SYMBOLS;

let failed = 0;
let total = 0;
function check(name, got, want) {
  total += 1;
  try {
    equal(got(), want);
    say(`  ✓ ${name}`);
  } catch (e) {
    failed += 1;
    let shown;
    try { shown = JSON.stringify(got()); } catch (e2) { shown = `오류: ${e2.message}`; }
    say(`  ✗ ${name}\n      기대: ${JSON.stringify(want)}\n      결과: ${shown}`);
  }
}

// '루트|' → '√|' 처럼 커서까지 함께 비교해요. 바뀌지 않으면 null
function run(marked, map = BASIC) {
  const cursor = marked.indexOf('|');
  const r = convert(marked.replace('|', ''), cursor, map);
  return r && `${r.text.slice(0, r.cursor)}|${r.text.slice(r.cursor)}`;
}
const conv = (from, to, map) => check(`${JSON.stringify(from)} → ${JSON.stringify(to)}`, () => run(from, map), to);

say('기본');
conv('루트|', '√|');
conv('sqrt|', '√|');
conv('SQRT|', '√|');

say('낱말의 끝부분만 바꾸기');
conv('2파이|', '2π|');
conv('x제곱|', 'x²|');
conv('f(x)적분|', 'f(x)∫|');

say('가장 긴 것 먼저');
conv('이중적분|', '∬|');
conv('x세제곱|', 'x³|');
conv('작은델타|', 'δ|');

say('커서 앞뒤의 글은 그대로');
conv('a 적분| b', 'a ∫| b');
conv('첫 줄\n파이|\n셋째 줄', '첫 줄\nπ|\n셋째 줄');
conv('루트|파이', '√|파이');

say('바꾸지 않는 경우');
conv('파이썬|', null);
conv('파이 |', null);
conv('이중 |적분', null);
conv('|', null);
conv('|루트', null);

say('낱말은 공백에서 끊겨요');
conv('이중 적분|', '이중 ∫|');
conv('파\n이|', null);

say('내 사전');
const mine = lib.buildSymbolMap('고윳값=λ\n파이=φ\n등호없는줄');
conv('고윳값|', 'λ|', mine);
conv('파이|', 'φ|', mine);
conv('루트|', '√|', mine);

say('돌려주는 값');
check("convertSymbolAt('2파이', 3)", () => {
  const { text, cursor, from, to, word, symbol } = convert('2파이', 3, BASIC);
  return { text, cursor, from, to, word, symbol };
}, { text: '2π', cursor: 2, from: 1, to: 3, word: '파이', symbol: 'π' });
check("word 는 적은 그대로 ('SQRT')", () => convert('SQRT', 4, BASIC).word, 'SQRT');

say(failed ? `\n${total}개 중 ${failed}개가 아직 안 맞아요.` : `\n${total}개 모두 통과했어요!`);
if (failed) {
  if (typeof process !== 'undefined') process.exitCode = 1;
  else quit(1);
}
