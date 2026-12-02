/* Worked example module (topic: agent-to-agent communication). REPLACE with your own topic.
   Shape: metadata → objectives → sections (html string, or function(root) for a dynamic section) → quiz → flash → terms.
   `after(root)` runs once the page is in the DOM: use it to fill diagram placeholders. */
SITE.add({
  id: 'a2a', track: '1 · Foundations', title: 'How two agents talk: discovery, tasks and messages', short: 'Agents talking (A2A)', minutes: 8,
  summary: 'The Agent2Agent (A2A) protocol in one sitting: how a client agent finds a remote agent, hands it a task and follows it to a result.',
  objectives: [
    'Explain what an Agent Card is and why a client reads it before sending anything.',
    'Name the four core objects: Agent Card, Task, Message, Artifact.',
    'Trace one request from discovery to a finished task, including the “needs input” detour.',
    'Say why delivery can be repeated and what that means for the receiving agent.'
  ],
  sections: [
    { id: 'why', title: 'Why a protocol between agents?', html: `
      <p>Without a shared contract every pair of agents needs a custom integration: its own auth, its own payload, its own way to report “still working”. A2A fixes the <b>contract</b>, not the agent: any client agent can call any server agent that speaks it.</p>
      <div class="callout"><b class="t">Roles, not kinds of agent</b>One agent is the <b>client</b> in a conversation (it asks) and the <b>server</b> in another (it answers). There is no special “sub-agent” type.</div>` },
    { id: 'objects', title: 'The four objects', html: `
      <div class="grid g2">
        <div class="card"><h3>Agent Card</h3><p>A JSON document the server publishes at a well-known URL: name, skills, endpoint, supported auth. The client’s “who are you and how do I call you?”.</p></div>
        <div class="card"><h3>Task</h3><p>The unit of work with an id and a <b>lifecycle</b>: submitted → working → (input-required) → completed / failed / canceled / rejected.</p></div>
        <div class="card"><h3>Message</h3><p>One turn of communication, from the user side or the agent side, made of typed <b>parts</b> (text, file, data).</p></div>
        <div class="card"><h3>Artifact</h3><p>The <b>output</b> of a task (a report, a file, structured data) — kept apart from the chat messages about it.</p></div>
      </div>` },
    { id: 'flow', title: 'One request, end to end', html: `<div class="dyn-flow"></div>
      <ol class="steps"><li><b>Discover</b> — fetch the Agent Card, check the skills match the need.</li><li><b>Send</b> — a message creates a task; the server answers with its state.</li><li><b>Follow</b> — poll or stream until a terminal state.</li><li><b>Collect</b> — read the artifacts of the completed task.</li></ol>` },
    { id: 'lab', title: 'Lab — the same message delivered twice', html: function (root) {
        root.innerHTML = `<p>Networks retry, so a server can receive the <b>same</b> message twice. Run the “naive” scenario and step the two deliveries so both read before either writes: the customer is charged twice. Then run the “safe” scenario: whatever the order, exactly once.</p><div class="dyn-lab"></div>`;
        SITE.interleave(root.querySelector('.dyn-lab'), {
          scenarios: [
            { name: 'Naive: check, then act', desc: 'Each delivery checks “seen?”, then acts. Step both deliveries once before stepping either again.',
              init: () => ({ seen: [], charges: 0 }),
              actors: ['delivery 1', 'delivery 2'].map((n) => ({ name: n, tag: 'msg-42', run: function* (st, say) {
                const dup = st.seen.includes('msg-42'); yield 'checked: ' + (dup ? 'seen' : 'new');
                if (dup) return say('a', n + ': already handled, skipped');
                st.charges++; st.seen.push('msg-42'); say('x', n + ': charged the customer');
              } })),
              check: (st, all) => all ? [{ ok: st.charges === 1, text: st.charges === 1 ? '✔ charged exactly once' : '✘ charged ' + st.charges + ' times' }] : [] },
            { name: 'Safe: version check + dedupe on message id', desc: 'The check and the write are one atomic step guarded by a version: a stale writer is rejected, re-reads and sees the message is known.',
              init: () => ({ version: 1, seen: [], charges: 0 }),
              actors: ['delivery 1', 'delivery 2'].map((n) => ({ name: n, tag: 'msg-42', run: function* (st, say) {
                for (;;) {
                  const v = st.version, dup = st.seen.includes('msg-42'); yield 'read v' + v;
                  if (dup) return say('a', n + ': already handled, skipped');
                  if (st.version !== v) { say('b', n + ': version moved (v' + st.version + '), re-read'); continue; }
                  st.charges++; st.seen.push('msg-42'); st.version++; say('g', n + ': charged once, wrote v' + st.version); return;
                }
              } })),
              check: (st, all) => all ? [{ ok: st.charges === 1, text: st.charges === 1 ? '✔ charged exactly once' : '✘ charged ' + st.charges + ' times' }] : [] }
          ]
        });
      } }
  ],
  quiz: [
    { q: 'What does a client agent read <b>first</b>, before sending a task?', options: ['The task history', 'The remote agent’s Agent Card', 'The artifacts', 'The server’s source code'], answer: [1], why: 'The card lists skills, endpoint and auth: it tells the client whether and how to call.', ref: 'A2A specification: Agent Card' },
    { q: 'Select ALL that are core A2A objects.', options: ['Agent Card', 'Task', 'Message', 'Artifact', 'Container image'], answer: [0, 1, 2, 3], why: 'Card (identity), Task (work + lifecycle), Message (a turn), Artifact (output). An image is a deployment detail.', ref: 'A2A specification: core objects' },
    { q: 'A task is in <code>input-required</code>. What happens next?', options: ['It has failed', 'The client sends another message on the same task to supply what is missing', 'The task is deleted', 'A new Agent Card is published'], answer: [1], why: 'It is an interrupted state, not a terminal one: the conversation continues on the same task.', ref: 'A2A specification: task lifecycle' },
    { q: 'Select ALL terminal task states (the task will not change again).', options: ['completed', 'failed', 'input-required', 'canceled', 'working'], answer: [0, 1, 3], why: 'completed, failed, canceled (and rejected) end the task. input-required and working are interim: the task can still move.', ref: 'A2A specification: task lifecycle' },
    { q: 'The client reads an Agent Card and none of the listed skills fit the job. What is the right move?', options: ['Send the task anyway and hope', 'Do not send it; pick another agent whose card matches', 'Edit the remote card', 'Retry the card request until it changes'], answer: [1], why: 'The card is the contract: skills and supported modes are declared up front, so a mismatch is detected before any work is sent.', ref: 'A2A specification: Agent Card' },
    { q: 'The same message arrives twice. What must the receiving agent do to stay correct?', options: ['Nothing; the network never repeats', 'Treat handling as idempotent: recognise the message id and not repeat its effect', 'Crash on purpose', 'Reject every message'], answer: [1], why: 'Retries make duplicates normal; correctness comes from idempotent handling, as in the lab.', ref: 'Lab above' }
  ],
  flash: [
    ['Agent Card', 'JSON at a well-known URL: who the agent is, its skills, endpoint and auth.'],
    ['Task lifecycle', 'submitted → working → (input-required) → completed | failed | canceled | rejected.'],
    ['Idempotent handling', 'Receiving a message twice has the effect of receiving it once.'],
    ['Terminal states', 'completed, failed, canceled, rejected: the task is over. input-required is not terminal.']
  ],
  after: function (root) {
    const h = root.querySelector('.dyn-flow');
    if (h) h.innerHTML = SITE.seq(['Client agent', 'Agent Card URL', 'Server agent'], [
      { f: 0, t: 1, l: 'GET agent card' }, { f: 1, t: 0, l: 'skills, endpoint, auth', k: 'ret' },
      { f: 0, t: 2, l: 'send message → new task' }, { f: 2, t: 0, l: 'task: working', k: 'ret' },
      { f: 2, l: 'needs more input', k: 'note' }, { f: 0, t: 2, l: 'message with the missing input' },
      { f: 2, t: 0, l: 'task: completed + artifact', k: 'ret' }
    ]);
  }
});
SITE.term('Agent Card', 'The JSON document an agent publishes to describe itself and how to call it.', 'a2a');
SITE.term('Task', 'The unit of work in A2A, with an id and a lifecycle of states.', 'a2a');
SITE.term('Idempotent', 'An operation whose repetition has the same effect as doing it once.', 'a2a');
SITE.term('Artifact', 'The output of a task, kept separate from the messages exchanged about it.', 'a2a');
