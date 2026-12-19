const form = document.querySelector('#chat-form');
const input = document.querySelector('#message');
const conversation = document.querySelector('#conversation');
const sendButton = document.querySelector('#send');
const voiceButton = document.querySelector('#voice');
const voiceStatus = document.querySelector('#voice-status');
let requestInFlight = false;

function setVoiceStatus(message) {
  voiceStatus.textContent = message ? ` · ${message}` : '';
}

function addUser(text) {
  const element = document.createElement('div');
  element.className = 'user-message';
  element.textContent = text;
  conversation.appendChild(element);
  conversation.scrollTop = conversation.scrollHeight;
}

function addAnswer(data) {
  const row = document.createElement('div');
  row.className = 'reply';
  const icon = document.createElement('div');
  icon.className = 'bot-icon';
  icon.textContent = '✳';
  const body = document.createElement('div');
  const title = document.createElement('strong');
  title.textContent = 'PeopleDesk';
  const answer = document.createElement('p');
  answer.className = 'answer';
  answer.textContent = data.answer;
  body.append(title, answer);

  if (data.sources?.length) {
    const sources = document.createElement('div');
    sources.className = 'sources';
    data.sources.forEach(source => {
      const tag = document.createElement('span');
      tag.className = 'source';
      tag.textContent = `${source.source} · ${source.section}`;
      sources.appendChild(tag);
    });
    body.appendChild(sources);
  }

  if ('speechSynthesis' in window) {
    const listen = document.createElement('button');
    listen.className = 'speak-answer';
    listen.type = 'button';
    listen.textContent = '▶ Listen';
    listen.addEventListener('click', () => speakAnswer(data.answer));
    body.appendChild(listen);
  }

  row.append(icon, body);
  conversation.appendChild(row);
  conversation.scrollTop = conversation.scrollHeight;
  return data.answer;
}

function speakAnswer(text) {
  if (!('speechSynthesis' in window)) {
    setVoiceStatus('Speech playback is unavailable in this browser.');
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text.replace(/\*\*/g, ''));
  utterance.lang = navigator.language || 'en-US';
  utterance.onerror = () => setVoiceStatus('Could not play audio. Check your device sound settings.');
  utterance.onend = () => setVoiceStatus('Answer spoken.');
  window.speechSynthesis.speak(utterance);
}

async function ask(text, speak = false) {
  const question = text.trim();
  if (!question || requestInFlight) return;

  requestInFlight = true;
  addUser(question);
  input.value = '';
  sendButton.disabled = true;
  voiceButton.disabled = true;
  document.querySelectorAll('[data-prompt]').forEach(button => { button.disabled = true; });
  const pending = document.createElement('div');
  pending.className = 'reply';
  pending.innerHTML = '<div class="bot-icon">✳</div><div><strong>PeopleDesk</strong><p class="answer">Looking that up…</p></div>';
  conversation.appendChild(pending);
  conversation.scrollTop = conversation.scrollHeight;

  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: question }),
    });
    if (!response.ok) throw new Error(`Agent returned ${response.status}`);
    const data = await response.json();
    pending.remove();
    const answer = addAnswer(data);
    if (speak) speakAnswer(answer);
  } catch (error) {
    pending.remove();
    addAnswer({
      answer: 'I could not connect to the helpdesk service. Check that the app is running, then try again.',
      sources: [],
    });
    if (speak) setVoiceStatus('The helpdesk service could not be reached.');
  } finally {
    requestInFlight = false;
    sendButton.disabled = false;
    if (voiceButton.dataset.voiceUnavailable !== 'true') voiceButton.disabled = false;
    document.querySelectorAll('[data-prompt]').forEach(button => { button.disabled = false; });
    input.focus();
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  ask(input.value);
});

input.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    ask(input.value);
  }
});

document.querySelectorAll('[data-prompt]').forEach(button => {
  button.addEventListener('click', () => ask(button.dataset.prompt));
});

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SpeechRecognition) {
  voiceButton.dataset.voiceUnavailable = 'true';
  voiceButton.disabled = true;
  voiceButton.querySelector('em').textContent = 'Voice unavailable';
  voiceButton.title = 'Voice input requires Chrome or Edge';
  setVoiceStatus('Voice input needs Chrome or Edge. Text chat still works.');
} else {
  const recognition = new SpeechRecognition();
  let recording = false;
  let transcript = '';
  let transcriptSubmitted = false;
  let recognitionError = false;
  recognition.lang = navigator.language || 'en-US';
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    recording = true;
    transcript = '';
    transcriptSubmitted = false;
    recognitionError = false;
    voiceButton.classList.add('listening');
    voiceButton.querySelector('em').textContent = 'Listening… tap to stop';
    setVoiceStatus('Listening. Speak your question now.');
  };

  recognition.onresult = event => {
    // A single spoken question can arrive in several result events. Collect only
    // final segments here; onend sends the combined utterance once.
    transcript = Array.from(event.results || [])
      .filter(result => result.isFinal)
      .map(result => result[0]?.transcript?.trim() || '')
      .filter(Boolean)
      .join(' ')
      .replace(/\s+/g, ' ')
      .trim();
    const preview = Array.from(event.results || [])
      .map(result => result[0]?.transcript?.trim() || '')
      .filter(Boolean)
      .join(' ')
      .replace(/\s+/g, ' ')
      .trim();
    setVoiceStatus(preview ? `Capturing: “${preview}”` : 'Listening for your complete question…');
  };

  recognition.onerror = event => {
    const messages = {
      'not-allowed': 'Microphone access was blocked. Allow it in browser settings, then retry.',
      'service-not-allowed': 'Speech recognition is unavailable. Try Chrome or Edge.',
      'no-speech': 'No speech was detected. Check your microphone and try again.',
      'audio-capture': 'No microphone was found. Connect a microphone and try again.',
      network: 'Speech recognition needs an internet connection. Check your connection and retry.',
    };
    recognitionError = true;
    setVoiceStatus(messages[event.error] || 'Voice input failed. Check microphone access and try again.');
  };

  recognition.onend = () => {
    recording = false;
    voiceButton.classList.remove('listening');
    voiceButton.querySelector('em').textContent = 'Ask by voice';
    if (recognitionError) return;
    if (!transcript) {
      setVoiceStatus('No complete question was captured. Try again.');
      return;
    }
    if (transcriptSubmitted) return;
    transcriptSubmitted = true;
    input.value = transcript;
    setVoiceStatus(`Heard: “${transcript}”`);
    ask(transcript, true);
  };

  voiceButton.addEventListener('click', () => {
    if (recording) {
      recognition.stop();
      setVoiceStatus('Finishing your question…');
      return;
    }
    try {
      setVoiceStatus('Requesting microphone access…');
      recognition.start();
    } catch (error) {
      setVoiceStatus('Voice is already active. Wait a moment, then retry.');
    }
  });
}
