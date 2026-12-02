SITE.add({
  id: 'tasks', track: '2 · Working together', title: 'Long-running work: states, streaming and interruptions', short: 'Tasks & streaming', minutes: 9,
  summary: 'A reply is not always instant. How a task reports progress, asks for input, can be cancelled, and how the client gets updates without polling forever.',
  objectives: [
    'Choose between blocking, streaming and push notification for a given job.',
    'Walk a task through its states, including the interrupted one.',
    'Explain why a cancel request is a request, not a guarantee.',
    'Decide what to do with the artifacts of a task that failed halfway.'
  ],
  sections: [
    { id: 'modes', title: 'Three ways to get the answer', html: `
      <div class="dyn-flow"></div>
      <table><thead><tr><th>Mode</th><th>How it works</th><th>Use when</th><th>Watch out for</th></tr></thead><tbody>
        <tr><td><b>Blocking</b></td><td>One request, one response when the task settles</td><td>Seconds of work</td><td>Timeouts on slow tasks</td></tr>
        <tr><td><b>Streaming</b></td><td>The server keeps the connection open and sends status and artifact updates (Server-Sent Events)</td><td>Visible progress, partial results</td><td>Dropped connections: be able to resume or re-read the task</td></tr>
        <tr><td><b>Push notification</b></td><td>The client registers a webhook; the server calls it on state changes</td><td>Hours of work, client not connected</td><td>The client needs a reachable, authenticated endpoint</td></tr>
      </tbody></table>
      <div class="callout"><b class="t">Always possible</b>Whatever the mode, the client can ask for the current state of a task by id. It is the safety net when a stream or a webhook is lost.</div>` },
    { id: 'interrupt', title: 'The interrupted state', html: `
      <p>A task can stop and wait for the client: a missing parameter, a confirmation, a credential. The state is <code>input-required</code> (or <code>auth-required</code>). It is not terminal: the client answers with another message <b>on the same task</b> and work resumes. If nobody answers, the server needs a policy (expire it, or fail it), because the task holds resources.</p>` },
    { id: 'lab', title: 'Lab — follow one task', html: function (root) {
        root.innerHTML = `<p>Step through a task that needs input once, then finishes. Watch which fields change and which never do.</p><div class="dyn-stepper"></div>`;
        SITE.stepper(root.querySelector('.dyn-stepper'), { steps: [
          { title: 'Message sent', note: 'The server creates the task and returns its id immediately.', state: { id: 't-7', status: 'submitted', history: 1, artifacts: [] } },
          { title: 'Work starts', note: 'Progress is reported; nothing is final.', state: { id: 't-7', status: 'working', history: 1, artifacts: [] } },
          { title: 'Needs a parameter', note: 'The agent asks a question as a message. The task is parked, not finished.', state: { id: 't-7', status: 'input-required', history: 2, artifacts: [] } },
          { title: 'Client answers on the same task', note: 'Same id: the answer is appended to the history and work resumes.', state: { id: 't-7', status: 'working', history: 3, artifacts: [] } },
          { title: 'Finished', note: 'Terminal. The output is an artifact, kept apart from the conversation.', state: { id: 't-7', status: 'completed', history: 4, artifacts: ['summary.md'] } }
        ] });
      } }
  ],
  quiz: [
    { q: 'A job takes four hours and the client cannot hold a connection open. Which mode fits?', options: ['Blocking', 'Streaming', 'Push notification, with a status lookup as fallback', 'Polling every millisecond'], answer: [2], why: 'A webhook removes the open connection; the lookup by task id covers a lost notification.', ref: 'Module: three ways to get the answer' },
    { q: 'A stream drops in the middle of a task. What should the client do first?', options: ['Resend the original message', 'Read the task by id to learn its current state, then resume following it', 'Assume the task failed', 'Open a second task'], answer: [1], why: 'Resending would create duplicate work; the task id is the handle that survives the connection.', ref: 'Module: three ways to get the answer' },
    { q: 'What does <code>input-required</code> mean?', options: ['The task failed validation', 'The agent waits for the client to supply something; the client replies on the same task', 'The task is finished', 'The client must open a new task'], answer: [1], why: 'It is an interrupted, non-terminal state.', ref: 'Module: the interrupted state' },
    { q: 'Select ALL true statements about cancelling a task.', options: ['A cancel is a request: the agent may already have finished', 'After cancelling, the client should read the final state instead of assuming it', 'Cancel always stops side effects that already happened', 'A task that completed first stays completed'], answer: [0, 1, 3], why: 'Work already done is not undone; the outcome is whatever state the task reports.', ref: 'Module: cancel is a request' },
    { q: 'A task fails after producing one of two artifacts. How should the client treat that artifact?', options: ['As valid output of the whole task', 'As partial output: usable only if the client knows it is complete on its own', 'Delete it silently', 'Ignore the failure'], answer: [1], why: 'Artifacts are attached to the task, not guaranteed complete; the terminal state tells you whether the job succeeded.', ref: 'Module: states' },
    { q: 'Why is “time out and send the same message again” risky for long tasks?', options: ['Servers forbid it', 'It can start a second task doing the same work; use the task id or an idempotent request instead', 'It always cancels the first task', 'It costs nothing'], answer: [1], why: 'Duplicate delivery and duplicate work are the failure mode the previous module’s lab demonstrated.', ref: 'Module 1 lab' }
  ],
  flash: [
    ['Three result modes', 'Blocking, streaming (SSE), push notification (webhook). Reading the task by id always works.'],
    ['input-required', 'Interrupted, not terminal: the client replies on the same task.'],
    ['Cancel', 'A request. Read the final state; finished work stays finished.']
  ],
  after: function (root) {
    const h = root.querySelector('.dyn-flow');
    if (h) h.innerHTML = SITE.flow([
      { t: 'Client', s: 'sends message', c: 'blue' }, { t: 'Server', s: 'creates task t-7', c: 'blue' },
      { t: 'Agent', s: 'works, may ask', c: 'amber' }, { t: 'Result', s: 'state + artifacts', c: 'green' }
    ], { per: 4, arrows: [[0, 1, 'send'], [1, 2], [2, 3]] });
  }
});
SITE.term('input-required', 'Task state meaning the agent waits for the client to supply information; not terminal.', 'tasks');
SITE.term('Streaming', 'Receiving status and artifact updates over an open connection (Server-Sent Events).', 'tasks');
SITE.term('Push notification', 'The server calls a webhook registered by the client when the task changes state.', 'tasks');
