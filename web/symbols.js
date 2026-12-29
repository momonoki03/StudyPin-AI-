/* 수학 기호 변환: 낱말을 적고 Tab을 누르면 기호로 바꿔요 (루트 → √)

   이 파일에는 화면이나 DB와 상관없는 함수만 둬요. 그래서 앱을 켜지 않고도 시험할 수 있어요.
   Tab, 한글 조합, 되돌리기 처리는 app.js 의 attachSymbolConvert() 에 있어요. */
'use strict';

// 기본 사전 { 낱말(소문자): 기호 }
const DEFAULT_SYMBOLS = {
  루트: '√', sqrt: '√',
  파이: 'π', pi: 'π',
  적분: '∫', int: '∫',
  이중적분: '∬',
  편미분: '∂', partial: '∂',
  시그마: 'Σ', sum: 'Σ',
  시그마소문자: 'σ',
  곱기호: 'Π', prod: 'Π',
  델타: 'Δ', 작은델타: 'δ',
  나블라: '∇', nabla: '∇',
  제곱: '²', 세제곱: '³',
  알파: 'α', 베타: 'β', 감마: 'γ',
  세타: 'θ', 람다: 'λ', 뮤: 'μ',
  엡실론: 'ε', 오메가: 'ω',
  도: '°', deg: '°',
  무한: '∞', inf: '∞',
  이하: '≤', le: '≤',
  이상: '≥', ge: '≥',
  같지않음: '≠', ne: '≠',
  근사: '≈', approx: '≈',
  화살표: '→', to: '→',
  양방향: '↔',
  플마: '±', pm: '±',
  곱하기: '×', times: '×',
  나누기: '÷', div: '÷',
  점곱: '·', cdot: '·',
  속함: '∈', in: '∈',
  모든: '∀', forall: '∀',
  존재: '∃', exists: '∃',
  그러므로: '∴',
};

// 설정의 "낱말=기호" 글을 사전으로 바꿔요. '='가 없는 줄은 무시해요
function parseSymbolMap(text) {
  const map = {};
  String(text || '').split('\n').forEach((line) => {
    const i = line.indexOf('=');
    const word = i < 0 ? '' : line.slice(0, i).trim().toLowerCase();
    const symbol = i < 0 ? '' : line.slice(i + 1).trim();
    if (word && symbol) map[word] = symbol;
  });
  return map;
}

// 기본 사전 + 내 사전 (같은 낱말이면 내 사전이 우선)
function buildSymbolMap(userText) {
  return Object.assign(Object.create(null), DEFAULT_SYMBOLS, parseSymbolMap(userText));
}

/* 커서 바로 앞의 낱말을 기호로 바꿔요.

   text   : 칸 전체 글
   cursor : 커서 위치 (selectionStart). text.slice(0, cursor) 가 커서 앞의 글이에요
   map    : { 낱말(소문자): 기호 }

   바꿀 게 없으면 null, 있으면 아래 여섯 가지를 담은 객체를 돌려줘요.
     text   : 바꾼 뒤의 전체 글
     cursor : 바꾼 뒤의 커서 위치 (기호 바로 뒤)
     from   : 바꾼 낱말이 시작하는 위치 (원래 글 기준)
     to     : 바꾼 낱말이 끝나는 위치 (원래 글 기준, 원래 cursor 와 같아요)
     word   : 원래 적혀 있던 낱말 (대소문자 그대로)
     symbol : 바꾼 기호

   예) convertSymbolAt('2파이', 3, map)
       → { text: '2π', cursor: 2, from: 1, to: 3, word: '파이', symbol: 'π' }

   규칙
   - 낱말 = 커서 앞에서 공백, 줄바꿈, 글의 시작까지의 글자들
   - 그 낱말의 "끝부분" 중 사전에 있는 가장 긴 것을 바꿔요 (이중적분 → ∬, '적분'만 바꾸지 않아요)
   - 커서 뒤의 글은 그대로 둬요
   - 대소문자는 구분하지 않아요 (SQRT 도 √)

   고친 뒤에는 tests/symbols_test.mjs 로 확인해요 (실행 방법은 그 파일 맨 위에 있어요). */
function convertSymbolAt(text, cursor, map) {
  // 1. 커서에서 왼쪽으로 가며 낱말이 시작하는 곳을 찾아요 (공백이나 글의 시작에서 멈춰요)
  let start = cursor;
  while (start > 0 && !/\s/.test(text[start - 1])) start -= 1;

  // 2. 낱말 전체부터 앞 글자를 하나씩 떼며 사전에서 찾아요. 긴 것부터 보니까 처음 찾은 게 가장 긴 거예요
  for (let from = start; from < cursor; from += 1) {
    const word = text.slice(from, cursor);
    const key = word.toLowerCase();
    if (Object.hasOwn(map, key)) {
      const symbol = map[key];
      return {
        text: text.slice(0, from) + symbol + text.slice(cursor),
        cursor: from + symbol.length,
        from,
        to: cursor,
        word,
        symbol,
      };
    }
  }
  return null; // 사전에 없어요
}

if (typeof module !== 'undefined') {
  module.exports = { convertSymbolAt, parseSymbolMap, buildSymbolMap, DEFAULT_SYMBOLS };
}
