SITE.add({
  id: 'capstone', track: '3 · Capstone', title: 'Capstone: diagnose real situations', short: 'Capstone', minutes: 8,
  summary: 'Scenario questions only: read a symptom, name the mechanism, choose the action.',
  objectives: ['Map a symptom to the mechanism behind it.', 'Choose the safe action when a message, stream or task misbehaves.', 'Explain the choice in one sentence.'],
  sections: [
    { id: 'table', title: 'Symptom → mechanism → action', html: `
      <table><thead><tr><th>You see…</th><th>It means</th><th>Do</th></tr></thead><tbody>
        <tr><td>Customer charged twice</td><td>The same message was handled twice without a dedupe</td><td>Make the handler idempotent on the message id</td></tr>
        <tr><td>Client shows “working” forever, stream closed</td><td>Connection lost, task state unknown to the client</td><td>Read the task by id, then resume or re-subscribe</td></tr>
        <tr><td>Task stuck in <code>input-required</code></td><td>Nobody answered the agent’s question</td><td>Notify the user; set an expiry policy</td></tr>
        <tr><td>Agent called with the wrong kind of job</td><td>Client skipped the Agent Card</td><td>Check skills and modes before sending</td></tr>
      </tbody></table>` }
  ],
  quiz: [
    { q: 'A client times out and resends a “create invoice” message. Two invoices exist. What was missing?', options: ['A faster network', 'Idempotent handling keyed on the message id (or a request id)', 'A bigger timeout only', 'Streaming'], answer: [1], why: 'Retries make duplicates normal; the receiver must make repeating the message harmless.', ref: 'Module 1 lab' },
    { q: 'A dashboard shows a task as <code>working</code> for two days, but the agent finished yesterday. Select ALL plausible causes.', options: ['The streaming connection dropped and the client never re-read the task', 'The webhook endpoint was unreachable and no fallback lookup exists', 'The agent produced two artifacts', 'The client cached the first status'], answer: [0, 1, 3], why: 'Every cause is a client that stopped asking after losing its update channel; the task itself is complete.', ref: 'Module 2: three ways to get the answer' },
    { q: 'An agent keeps asking for a missing parameter and the user left. What should the system do?', options: ['Leave the task open forever', 'Apply an expiry policy and tell the user; the task holds resources', 'Complete it with empty output', 'Delete the agent'], answer: [1], why: 'input-required is not terminal, so something must end it.', ref: 'Module 2: the interrupted state' },
    { q: 'Cancel was sent, but the final state is <code>completed</code>. Is that a bug?', options: ['Yes, the server ignored the cancel', 'No: the agent finished before the request arrived; a cancel is a request', 'Yes, cancelled tasks cannot complete', 'No, but only for streaming'], answer: [1], why: 'The client must read the state, not infer it from what it asked.', ref: 'Module 2: cancel' },
    { q: 'Which check would have prevented sending a translation job to a code-review agent?', options: ['Retrying with backoff', 'Reading its Agent Card and comparing skills before sending', 'Using push notifications', 'Adding artifacts'], answer: [1], why: 'The card declares what the agent can do.', ref: 'Module 1: Agent Card' }
  ],
  flash: [['Charged twice', 'Duplicate handling: dedupe on the message id.'], ['Forever “working”', 'Lost update channel: read the task by id.'], ['Stuck input-required', 'Nobody answered: notify and expire.']]
});
SITE.term('Capstone scenario', 'A question built from a symptom rather than a definition.', 'capstone');
