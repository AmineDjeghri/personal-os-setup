/* Tool pages: labs gallery and a one-page cheat sheet (printable). `group: 'Tools'` puts them on the home page. */
SITE.page({
  id: 'labs', group: 'Tools', icon: '⚗', title: 'Labs', short: 'Labs',
  summary: 'Interactive simulators from the modules, gathered in one place.',
  render: function (root) {
    root.innerHTML = `<h2>Task lifecycle walk-through</h2><div id="l1"></div>`;
    SITE.stepper(root.querySelector('#l1'), {
      intro: 'Step through a task from creation to result and watch its stored state.',
      steps: [
        { title: 'Client sends a message', note: 'The server creates a task.', state: { task: 't-1', status: 'submitted', artifacts: [] } },
        { title: 'Agent starts work', note: 'The server reports progress.', state: { task: 't-1', status: 'working', artifacts: [] } },
        { title: 'Agent needs input', note: 'Interrupted, not finished.', state: { task: 't-1', status: 'input-required', artifacts: [] } },
        { title: 'Client answers, agent finishes', note: 'Terminal state with an artifact.', state: { task: 't-1', status: 'completed', artifacts: ['report.md'] } }
      ]
    });
  }
});
SITE.page({
  id: 'cheat', group: 'Tools', icon: '☰', title: 'One-page cheat sheet', short: 'Cheat sheet',
  summary: 'Everything essential on one printable page (Ctrl/Cmd+P).',
  render: function (root) {
    root.innerHTML = `<div class="grid g2">
      <div class="card"><h3>A2A in 4 lines</h3><ul><li>Client asks, server answers (roles, not kinds)</li><li>Agent Card = discovery</li><li>Task = work + lifecycle; Message = a turn; Artifact = output</li><li>Handlers must be idempotent</li></ul></div>
      <div class="card"><h3>Task states</h3><ol><li>submitted → working</li><li>input-required (loop back)</li><li>completed / failed / canceled / rejected</li></ol></div></div>
      <div class="callout red"><b class="t">Remember</b>Duplicates are normal; design for them.</div>`;
  }
});
