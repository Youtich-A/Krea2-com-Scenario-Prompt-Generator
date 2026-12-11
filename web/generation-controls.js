(() => {
  async function cancel(id) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const response = await fetch('/api/generation/cancel', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id })
      });
      if (!response.ok) throw Error('取消请求发送失败，请重试。');
      if ((await response.json()).accepted) return true;
      if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 120));
    }
    return false;
  }

  window.cancelK2Generation = cancel;
})();
