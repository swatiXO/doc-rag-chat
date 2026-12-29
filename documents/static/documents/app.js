const $ = (id) => document.getElementById(id);
const csrf = () => document.querySelector('[name=csrfmiddlewaretoken]').value;
let documentId = null;

const post = (url, body) => fetch(url, { method: 'POST', body, headers: { 'X-CSRFToken': csrf() } });

async function errorFrom(response) {
  try { return (await response.json()).error || 'Something went wrong.'; } catch { return 'Something went wrong.'; }
}

// Document and model text is only ever set with textContent, so markup inside it is never run.
function addMessage(role, text) {
  const box = document.createElement('div');
  box.className = `message ${role}`;
  box.dir = 'auto';
  const p = document.createElement('p');
  p.textContent = text;
  box.append(p);
  $('messages').append(box);
  return { box, p };
}

function addSources(box, sources) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = `${sources.length} passages used`;
  details.append(summary);
  for (const s of sources) {
    const p = document.createElement('p');
    p.textContent = `[${s.n}]${s.page ? ` page ${s.page}` : ''} (similarity ${s.score}): ${s.text}`;
    details.append(p);
  }
  box.append(details);
}

$('upload').addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = event.target.querySelector('button');
  button.disabled = true;
  $('status').textContent = 'Reading and indexing…';
  try {
    const response = await post('/documents/', new FormData(event.target));
    if (!response.ok) { $('status').textContent = await errorFrom(response); return; }
    const doc = await response.json();
    documentId = doc.id;
    $('title').textContent = doc.title;
    $('messages').replaceChildren();
    $('chat').hidden = false;
    $('status').textContent = `Ready: ${doc.chunks} passages indexed.`;
    $('question').focus();
  } catch { $('status').textContent = 'The server could not be reached.'; }
  finally { button.disabled = false; }
});

$('ask').addEventListener('submit', async (event) => {
  event.preventDefault();
  const question = $('question').value.trim();
  if (!question) return;
  const button = event.target.querySelector('button');
  button.disabled = true;
  $('question').value = '';
  addMessage('user', question);
  const { box, p } = addMessage('assistant', 'Thinking…');
  try {
    const response = await post(`/documents/${documentId}/ask/`, new URLSearchParams({ question }));
    if (!response.ok) { p.textContent = await errorFrom(response); return; }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '', answer = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const part = JSON.parse(line);
        if (part.sources) addSources(box, part.sources);
        if (part.token) { answer += part.token; p.textContent = answer; }
        if (part.error) p.textContent = part.error;
      }
    }
  } catch { p.textContent = 'The connection was lost.'; }
  finally { button.disabled = false; $('question').focus(); }
});

$('delete').addEventListener('click', async () => {
  const response = await post(`/documents/${documentId}/delete/`);
  if (response.ok) { documentId = null; $('chat').hidden = true; $('status').textContent = 'Document deleted.'; }
});
