const $ = (selector) => document.querySelector(selector);
const todayKey = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Taipei' });
let lesson = null;
let showChinese = true;

$('#today').textContent = new Intl.DateTimeFormat('zh-TW', { dateStyle: 'full', timeZone: 'Asia/Taipei' }).format(new Date());
$('#issue').textContent = '每日更新';

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));

function getWords() {
  try { return JSON.parse(localStorage.getItem('dailyWords') || '[]'); }
  catch { return []; }
}

function setWords(words) {
  localStorage.setItem('dailyWords', JSON.stringify(words));
  renderWordList();
}

function renderStory() {
  const story = $('#story');
  story.replaceChildren();
  for (const [english, chinese] of lesson?.paras || []) {
    const en = document.createElement('p');
    en.textContent = english;
    story.append(en);
    const zh = document.createElement('p');
    zh.className = `zh${showChinese ? '' : ' hidden'}`;
    zh.textContent = chinese;
    story.append(zh);
  }
  $('#biBtn').classList.toggle('active', showChinese);
  $('#enBtn').classList.toggle('active', !showChinese);
}

function renderVocab() {
  const saved = getWords().map((word) => word.word.toLowerCase());
  $('#vocab').innerHTML = (lesson?.words || []).map(([word, pronunciation, meaning, example]) => `
    <div class="word"><div class="word-top"><div><b>${escapeHtml(word)}</b><span class="pron">${escapeHtml(pronunciation)}</span></div>
    <button class="saveword ${saved.includes(word.toLowerCase()) ? 'saved' : ''}" aria-label="加入生字本" data-word="${escapeHtml(word)}" data-meaning="${escapeHtml(meaning)}">${saved.includes(word.toLowerCase()) ? '♥' : '♡'}</button></div>
    <div class="meaning">${escapeHtml(meaning)}</div><div class="example">${escapeHtml(example)}</div></div>`).join('');
}

function renderWordList() {
  const words = getWords();
  $('#wordList').innerHTML = words.map((word, index) => `<span class="chip" title="${escapeHtml(word.meaning)}">${escapeHtml(word.word)}<button aria-label="刪除" data-remove-word="${index}">×</button></span>`).join('');
  $('#wordCount').textContent = words.length ? `${words.length} 個字詞 · 點一下 × 移除` : '還沒有字詞，從文章書籤加入或在上方輸入。';
}

function renderQuiz() {
  $('#questions').innerHTML = (lesson?.qs || []).map((question, index) => `
    <div class="q" data-q="${index}"><p>${index + 1}. ${escapeHtml(question[0])}</p>
    ${question[1].map((option, choice) => `<label class="option"><input type="radio" name="q${index}" value="${choice}">${escapeHtml(option)}</label>`).join('')}
    <div class="feedback"></div></div>`).join('');
  $('#result').textContent = '';
  $('#submitQuiz').disabled = false;
}

function hideLesson() {
  ['#articleControls', '.vocab-head', '#vocab', '.quiz'].forEach((selector) => $(selector).classList.add('hidden'));
  $('#sourceLink').classList.add('hidden');
}

function showNoNew(message = '今天暫時沒有新的未讀文章，稍後再回來看看。') {
  lesson = null;
  hideLesson();
  $('#title').textContent = '今天暫無新文章';
  $('#zhTitle').textContent = '沒有重播舊文';
  $('#dek').textContent = message;
  $('#story').textContent = '新文章會在 VOA Learning English 發布後自動加入。';
  $('#issue').textContent = '等待新稿';
}

async function loadDaily() {
  try {
    const response = await fetch(`./current.json?${Date.now()}`, { cache: 'no-store' });
    if (!response.ok) throw new Error('daily data unavailable');
    const data = await response.json();
    if (data.status === 'no-new') return showNoNew();
    if (data.status !== 'published' || !Array.isArray(data.paragraphs) || !data.paragraphs.length) {
      return showNoNew('第一篇新文章正在準備中，請稍後再開啟。');
    }
    lesson = {
      title: data.title,
      zhTitle: data.titleZh || '',
      dek: data.summaryZh || data.summary || '',
      paras: data.paragraphs.map((paragraph) => [paragraph.en, paragraph.zh]),
      words: (data.words || []).map((word) => [word.word, '', word.meaning, word.example]),
      qs: (data.questions || []).map((question) => [question.question, question.options, question.answer])
    };
    $('#title').textContent = lesson.title;
    $('#zhTitle').textContent = lesson.zhTitle;
    $('#dek').textContent = lesson.dek;
    $('#issue').textContent = data.published ? new Date(data.published).toLocaleDateString('zh-TW', { timeZone: 'Asia/Taipei' }) : data.checkedOn;
    const words = lesson.paras.reduce((total, paragraph) => total + paragraph[0].split(/\s+/).length, 0);
    $('#minutes').textContent = `${Math.max(3, Math.ceil(words / 130))} MIN READ`;
    const sourceUrl = new URL(data.url);
    if (sourceUrl.hostname === 'learningenglish.voanews.com') {
      $('#sourceLink').href = sourceUrl.href;
      $('#sourceLink').classList.remove('hidden');
    }
    ['#articleControls', '.vocab-head', '#vocab', '.quiz'].forEach((selector) => $(selector).classList.remove('hidden'));
    renderStory();
    renderVocab();
    renderQuiz();
  } catch {
    showNoNew('每日新聞服務尚未連線。請稍後重試，或查看 VOA 原文入口。');
  }
}

function updateProgress() {
  const complete = localStorage.getItem(`readDone:${todayKey}`);
  const score = localStorage.getItem(`quizDone:${todayKey}`) || '0/0';
  $('#readStatus').innerHTML = complete ? '<span class="today-check">✓ 今日已完成</span>' : '閱讀中';
  $('#progress').style.width = complete ? '100%' : '0%';
  $('#progressText').textContent = complete ? `今天閱讀完成 · 測驗 ${score} 題答對` : '今天完成閱讀與測驗，累積你的第一天。';
  let streak = 0;
  const date = new Date(`${todayKey}T12:00:00+08:00`);
  while (localStorage.getItem(`readDone:${new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Taipei' }).format(date)}`)) {
    streak++;
    date.setDate(date.getDate() - 1);
  }
  $('#streak').textContent = streak;
}

function toast(message) {
  const element = $('#toast');
  element.textContent = message;
  element.classList.add('show');
  setTimeout(() => element.classList.remove('show'), 1800);
}

$('#biBtn').onclick = () => { showChinese = true; if (lesson) renderStory(); };
$('#enBtn').onclick = () => { showChinese = false; if (lesson) renderStory(); };
$('#speakBtn').onclick = () => {
  if (!lesson) return;
  if (!('speechSynthesis' in window)) return toast('此瀏覽器不支援朗讀');
  speechSynthesis.cancel();
  const speech = new SpeechSynthesisUtterance(lesson.paras.map((paragraph) => paragraph[0]).join(' '));
  speech.lang = 'en-US'; speech.rate = 0.88; speechSynthesis.speak(speech);
};
$('#vocab').addEventListener('click', (event) => {
  const button = event.target.closest('[data-word]');
  if (!button) return;
  const words = getWords();
  if (words.some((word) => word.word.toLowerCase() === button.dataset.word.toLowerCase())) return toast('這個字已在生字本');
  words.unshift({ word: button.dataset.word, meaning: button.dataset.meaning });
  setWords(words); renderVocab(); toast('已加入生字本');
});
$('#wordList').addEventListener('click', (event) => {
  const button = event.target.closest('[data-remove-word]');
  if (!button) return;
  const words = getWords(); words.splice(Number(button.dataset.removeWord), 1); setWords(words);
});
$('#addWord').onclick = () => {
  const value = $('#newWord').value.trim(); if (!value) return;
  const words = getWords();
  if (words.some((word) => word.word.toLowerCase() === value.toLowerCase())) return toast('這個字已經記錄過');
  words.unshift({ word: value, meaning: '待補充' }); setWords(words); $('#newWord').value = ''; toast('已記下來');
};
$('#newWord').addEventListener('keydown', (event) => { if (event.key === 'Enter') $('#addWord').click(); });
$('#submitQuiz').onclick = () => {
  if (!lesson) return;
  let correct = 0, answered = 0;
  lesson.qs.forEach((question, index) => {
    const box = document.querySelector(`[data-q="${index}"]`), picked = box.querySelector('input:checked'), feedback = box.querySelector('.feedback');
    if (!picked) { feedback.textContent = '請選一個答案'; feedback.style.color = '#9b7a54'; return; }
    answered++;
    if (Number(picked.value) === question[2]) { correct++; feedback.textContent = '✓ 答對了'; feedback.style.color = '#315c49'; }
    else { feedback.textContent = `再想想：${question[1][question[2]]}`; feedback.style.color = '#bd6846'; }
  });
  if (answered < lesson.qs.length) return $('#result').textContent = '完成所有題目再送出';
  $('#result').textContent = `${correct} / ${lesson.qs.length} 正確`;
  $('#submitQuiz').disabled = true;
  localStorage.setItem(`readDone:${todayKey}`, '1');
  localStorage.setItem(`quizDone:${todayKey}`, `${correct}/${lesson.qs.length}`);
  updateProgress(); toast(correct === lesson.qs.length ? '太棒了！全部答對' : '完成今日測驗，明天再複習一次');
};

renderWordList();
updateProgress();
loadDaily();
if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
  window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js').catch(() => {}));
}
