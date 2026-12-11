(() => {
  const panel = document.querySelector('[data-qwen-runtime]');
  if (!panel) return;
  const buttons = [...panel.querySelectorAll('[data-qwen-mode]')];
  const status = panel.querySelector('[data-qwen-status]');
  let state = null, changing = false, revision = 0;

  function render(next, message = '') {
    state = next;
    for (const button of buttons) {
      const selected = next?.source !== 'remote' && next?.mode === button.dataset.qwenMode;
      button.setAttribute('aria-pressed', String(selected));
      button.disabled = changing || !next || next.switchable === false || next.source === 'remote' || next.busy || Boolean(next.target) ||
        (selected && next.ready);
    }
    if (next?.source === 'remote' && !message) {
      status.textContent = '网络模型 · ' + next.remote_model;
      return;
    }
    status.textContent = message || next?.error || (next?.target
      ? '正在切到 ' + next.target.toUpperCase() + '…'
      : next?.ready
        ? (next.mode === 'cpu' ? 'CPU 推理 · ' + next.cpu_threads + ' 线程' : next.mode === 'gpu' ? 'GPU 推理' : '外部本机模型') +
          (next.busy ? ' · 生成中' : '')
        : '正在连接本地 Qwen…');
  }

  async function refresh() {
    if (changing) return;
    const ticket = ++revision;
    try {
      const response = await fetch('/api/runtime');
      if (!response.ok) throw Error();
      const next = await response.json();
      if (ticket === revision && !changing) render(next);
    } catch (_) {
      if (ticket === revision && !changing) render(null, '设备状态暂时不可用');
    }
  }

  for (const button of buttons) {
    button.addEventListener('click', async () => {
      if (changing || !state) return;
      const mode = button.dataset.qwenMode;
      const previous = state;
      changing = true;
      revision++;
      render({...previous, target:mode, error:''});
      let next = previous, message = '';
      try {
        const response = await fetch('/api/runtime', {
          method:'POST',
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({mode})
        });
        const result = await response.json();
        if ('ready' in result) next = result;
        if (!response.ok) message = result.error || '设备切换暂时不可用';
      } catch (_) {
        message = '本机服务暂时不可用';
      } finally {
        changing = false;
        render(next, message);
      }
    });
  }

  render(null);
  refresh();
  setInterval(refresh, 2200);
})();
