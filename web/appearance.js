/* 外观：底色、强调色与背景图。
   设置存在 localStorage（三页共用），背景图存在本机服务，刷新和换页都不会丢。 */
(function () {
  'use strict';

  var KEY = 'k2-appearance';
  var BASES = [
    { id: 'ink', name: '墨黑', bg: '#07070a', bg2: '#0a0b0f', panel: '#0e0f14', panel2: '#14151b', panel3: '#1c1d25', fg: '#f2efe8' },
    { id: 'abyss', name: '深海', bg: '#05080f', bg2: '#080c15', panel: '#0b1019', panel2: '#111825', panel3: '#18212f', fg: '#eef2f8' },
    { id: 'umber', name: '赭石', bg: '#0b0806', bg2: '#0f0b08', panel: '#14100c', panel2: '#1b1611', panel3: '#241d16', fg: '#f4ece0' },
    { id: 'moss', name: '苔绿', bg: '#060a08', bg2: '#090e0b', panel: '#0d1310', panel2: '#131b16', panel3: '#1a241d', fg: '#eef3ec' }
  ];
  var ACCENTS = [
    { id: 'amber', name: '白垩光', value: '#ffb454' },
    { id: 'cobalt', name: '钴蓝', value: '#6ea0ff' },
    { id: 'jade', name: '青瓷', value: '#5fd4b0' },
    { id: 'crimson', name: '绯红', value: '#ff6b5e' },
    { id: 'violet', name: '堇紫', value: '#b592ff' },
    { id: 'bone', name: '骨白', value: '#e9e4d8' }
  ];
  var COBALT = '#6ea0ff';
  var DEFAULTS = { base: 'ink', accent: '#ffb454', dim: 78 };

  function clamp(value, low, high) { return Math.min(high, Math.max(low, value)); }

  function read() {
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (error) { saved = {}; }
    var base = BASES.some(function (item) { return item.id === saved.base; }) ? saved.base : DEFAULTS.base;
    var accent = /^#[0-9a-f]{6}$/i.test(saved.accent || '') ? saved.accent.toLowerCase() : DEFAULTS.accent;
    var dim = Number(saved.dim);
    return { base: base, accent: accent, dim: isFinite(dim) ? clamp(Math.round(dim), 30, 95) : DEFAULTS.dim };
  }

  function write(settings) {
    try { localStorage.setItem(KEY, JSON.stringify(settings)); } catch (error) { /* 隐私模式下存不了就算了 */ }
  }

  function channels(hex) {
    return [1, 3, 5].map(function (start) { return parseInt(hex.slice(start, start + 2), 16); });
  }

  function rgba(hex, alpha) {
    return 'rgba(' + channels(hex).join(',') + ',' + alpha + ')';
  }

  function lighten(hex, amount) {
    return '#' + channels(hex).map(function (value) {
      return Math.round(value + (255 - value) * amount).toString(16).padStart(2, '0');
    }).join('');
  }

  function inkFor(hex) {
    var rgb = channels(hex).map(function (value) {
      var part = value / 255;
      return part <= 0.03928 ? part / 12.92 : Math.pow((part + 0.055) / 1.055, 2.4);
    });
    var luminance = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
    return luminance > 0.32 ? '#09090b' : '#fbf9f4';
  }

  function apply(settings) {
    var base = BASES.filter(function (item) { return item.id === settings.base; })[0] || BASES[0];
    var style = document.documentElement.style;
    var pairs = {
      '--bg': base.bg, '--bg2': base.bg2, '--panel': base.panel, '--panel2': base.panel2, '--panel3': base.panel3,
      '--fg': base.fg, '--dim': rgba(base.fg, '.66'), '--faint': rgba(base.fg, '.4'),
      '--line': rgba(base.fg, '.12'), '--line2': rgba(base.fg, '.24'), '--line3': rgba(base.fg, '.42'),
      '--accent': settings.accent, '--accent-soft': rgba(settings.accent, '.13'),
      '--accent-hi': lighten(settings.accent, 0.22), '--ink': inkFor(settings.accent),
      '--glow': rgba(settings.accent, '.08'), '--glow2': rgba(COBALT, '.06'),
      '--top-bg': rgba(base.bg, '.84'), '--scrim': rgba(base.bg, '.74')
    };
    Object.keys(pairs).forEach(function (name) { style.setProperty(name, pairs[name]); });
    document.documentElement.dataset.base = base.id;
  }

  var STYLE = [
    '.k2-bg{position:fixed;inset:0;z-index:-1;background-size:cover;background-position:center;background-repeat:no-repeat;pointer-events:none}',
    '.k2-bg i{position:absolute;inset:0;background:var(--bg);opacity:var(--k2-dim,.78)}',
    '.k2-look{height:28px;padding:0 10px;border:1px solid var(--line);background:transparent;color:var(--dim);cursor:pointer;font-size:12px;white-space:nowrap;transition:background .25s,color .25s,border-color .25s}',
    '.k2-look:hover{background:var(--fg);color:var(--ink);border-color:var(--fg)}',
    '.k2-mask{position:fixed;inset:0;z-index:120;display:grid;place-items:center;padding:20px;background:var(--scrim);backdrop-filter:blur(10px)}',
    '.k2-mask[hidden]{display:none}',
    '.k2-card{width:min(520px,100%);max-height:86vh;overflow:auto;padding:24px;border:1px solid var(--line);background:var(--panel);color:var(--fg);font:400 14px/1.65 var(--cn)}',
    '.k2-card header{display:flex;align-items:center;justify-content:space-between;margin-bottom:6px}',
    '.k2-card header b{font-size:16px;letter-spacing:.06em}',
    '.k2-card h4{margin:20px 0 10px;font:600 11px/1 var(--mono);letter-spacing:.14em;color:var(--faint);text-transform:uppercase}',
    '.k2-card p{margin:10px 0 0;color:var(--dim);font-size:12.5px;line-height:1.75}',
    '.k2-chips{display:flex;flex-wrap:wrap;gap:8px}',
    '.k2-chip{display:inline-flex;align-items:center;gap:8px;height:34px;padding:0 12px;border:1px solid var(--line);background:transparent;color:var(--dim);cursor:pointer;font-size:13px;transition:border-color .25s,color .25s,background .25s}',
    '.k2-chip:hover{color:var(--fg);border-color:var(--line2)}',
    '.k2-chip[aria-pressed=true]{border-color:var(--accent);color:var(--fg);background:var(--accent-soft)}',
    '.k2-dot{width:12px;height:12px;border:1px solid var(--line2);flex:0 0 auto}',
    '.k2-row{display:flex;flex-wrap:wrap;align-items:center;gap:10px}',
    '.k2-btn{height:34px;padding:0 14px;border:1px solid var(--line2);background:transparent;color:var(--fg);cursor:pointer;font-size:13px;transition:background .25s,color .25s,border-color .25s}',
    '.k2-btn:hover:not(:disabled){background:var(--fg);color:var(--ink);border-color:var(--fg)}',
    '.k2-btn:disabled{opacity:.4;cursor:not-allowed}',
    '.k2-x{width:28px;height:28px;border:1px solid var(--line);background:transparent;color:var(--dim);cursor:pointer;font-size:15px;line-height:1}',
    '.k2-x:hover{background:var(--fg);color:var(--ink)}',
    '.k2-card input[type=color]{width:34px;height:34px;padding:0;border:1px solid var(--line);background:transparent;cursor:pointer}',
    '.k2-card input[type=range]{flex:1;min-width:140px;accent-color:var(--accent)}',
    '.k2-note{min-height:20px;margin-top:14px;font-size:12.5px;color:var(--dim)}',
    '.k2-note.is-error{color:var(--err)}'
  ].join('');

  var settings = read();
  apply(settings);

  function readDataUrl(blob) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(new Error('读不出这个文件。')); };
      reader.readAsDataURL(blob);
    });
  }

  function toDataUrl(file, maxWidth) {
    if (file.size <= 900 * 1024 && /^image\/(png|jpeg|webp)$/.test(file.type)) return readDataUrl(file);
    return createImageBitmap(file).then(function (bitmap) {
      var scale = Math.min(1, maxWidth / bitmap.width);
      var canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      var context = canvas.getContext('2d');
      context.fillStyle = '#000';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return new Promise(function (resolve, reject) {
        canvas.toBlob(function (blob) {
          if (blob) resolve(blob); else reject(new Error('这张图处理失败。'));
        }, 'image/jpeg', 0.86);
      });
    }).then(readDataUrl);
  }

  function post(path, body) {
    return fetch(path, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (value) {
        if (!response.ok) throw new Error(value.error || '本机服务没有回应。');
        return value;
      });
    });
  }

  function build() {
    var style = document.createElement('style');
    style.id = 'k2-appearance-style';
    style.textContent = STYLE;
    document.head.appendChild(style);

    var layer = document.createElement('div');
    layer.className = 'k2-bg';
    layer.hidden = true;
    layer.appendChild(document.createElement('i'));
    document.body.prepend(layer);

    var mask = document.createElement('div');
    mask.className = 'k2-mask';
    mask.hidden = true;
    mask.innerHTML = [
      '<div class="k2-card" role="dialog" aria-modal="true" aria-label="外观">',
      '<header><b>外观</b><button class="k2-x" type="button" data-act="close" aria-label="关闭">×</button></header>',
      '<h4>底色</h4><div class="k2-chips" data-group="base"></div>',
      '<h4>强调色</h4><div class="k2-chips" data-group="accent"></div>',
      '<div class="k2-row" style="margin-top:10px"><input type="color" id="k2Accent" aria-label="自定义强调色"><span class="k2-btn" data-act="custom" role="button" tabindex="0">自定义颜色</span></div>',
      '<h4>背景图</h4>',
      '<div class="k2-row"><button class="k2-btn" type="button" data-act="pick">选择图片…</button>',
      '<button class="k2-btn" type="button" data-act="clear">恢复纯色</button>',
      '<input type="file" accept="image/png,image/jpeg,image/webp" hidden></div>',
      '<p>背景图存在本机服务里，三个页面共用。图片越暗越不抢内容。</p>',
      '<div class="k2-row" style="margin-top:10px"><span class="mono">遮罩</span><input type="range" id="k2Dim" min="30" max="95" step="1" aria-label="背景遮罩浓度"></div>',
      '<div class="k2-row" style="margin-top:18px"><button class="k2-btn" type="button" data-act="reset">恢复默认</button></div>',
      '<div class="k2-note" id="k2Note" role="status"></div>',
      '</div>'
    ].join('');
    document.body.appendChild(mask);

    var trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.className = 'k2-look';
    trigger.textContent = '外观';
    trigger.setAttribute('aria-haspopup', 'dialog');
    var host = document.querySelector('.top-right');
    var help = document.getElementById('btnHelp');
    if (host) { if (help && help.parentElement === host) host.insertBefore(trigger, help); else host.appendChild(trigger); }
    else { trigger.style.cssText = 'position:fixed;right:14px;bottom:14px;z-index:110'; document.body.appendChild(trigger); }

    var note = mask.querySelector('#k2Note');
    var say = function (message, isError) {
      note.textContent = message || '';
      note.classList.toggle('is-error', !!isError);
    };
    var background = '';

    function paintBackground() {
      layer.hidden = !background;
      layer.style.backgroundImage = background ? 'url("' + background + '")' : 'none';
      layer.style.setProperty('--k2-dim', String(settings.dim / 100));
    }

    function paintChips() {
      mask.querySelectorAll('.k2-chip').forEach(function (chip) {
        var group = chip.parentElement.dataset.group;
        var on = group === 'base' ? chip.dataset.id === settings.base : chip.dataset.value === settings.accent;
        chip.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      mask.querySelector('#k2Accent').value = settings.accent;
      mask.querySelector('#k2Dim').value = String(settings.dim);
    }

    function commit() {
      write(settings);
      apply(settings);
      paintChips();
      paintBackground();
    }

    function fillChips(group, items, valueOf) {
      var box = mask.querySelector('[data-group="' + group + '"]');
      items.forEach(function (item) {
        var chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'k2-chip';
        chip.dataset.id = item.id;
        chip.dataset.value = valueOf(item);
        chip.innerHTML = '<span class="k2-dot" style="background:' + (group === 'base' ? item.panel3 : item.value) + '"></span>' + item.name;
        box.appendChild(chip);
      });
    }
    fillChips('base', BASES, function (item) { return item.bg; });
    fillChips('accent', ACCENTS, function (item) { return item.value; });

    mask.addEventListener('click', function (event) {
      if (event.target === mask) { close(); return; }
      var chip = event.target.closest('.k2-chip');
      if (chip) {
        if (chip.parentElement.dataset.group === 'base') settings.base = chip.dataset.id;
        else settings.accent = chip.dataset.value;
        say('');
        commit();
        return;
      }
      var act = event.target.closest('[data-act]');
      if (!act) return;
      var action = act.dataset.act;
      if (action === 'close') close();
      else if (action === 'custom') mask.querySelector('#k2Accent').click();
      else if (action === 'pick') mask.querySelector('input[type=file]').click();
      else if (action === 'clear') {
        act.disabled = true;
        post('/api/appearance', { clear: true }).then(function () {
          background = '';
          paintBackground();
          say('已恢复纯色背景。');
        }).catch(function (error) { say(error.message, true); })
          .finally(function () { act.disabled = false; });
      } else if (action === 'reset') {
        settings = { base: DEFAULTS.base, accent: DEFAULTS.accent, dim: DEFAULTS.dim };
        commit();
        say('配色已恢复默认。背景图保留，如需清除请点「恢复纯色」。');
      }
    });

    mask.querySelector('#k2Accent').addEventListener('input', function (event) {
      settings.accent = event.target.value.toLowerCase();
      commit();
    });
    mask.querySelector('#k2Dim').addEventListener('input', function (event) {
      settings.dim = clamp(Math.round(Number(event.target.value)), 30, 95);
      commit();
    });
    mask.querySelector('input[type=file]').addEventListener('change', function (event) {
      var file = event.target.files[0];
      event.target.value = '';
      if (!file) return;
      say('正在上传背景图…');
      toDataUrl(file, 2400).then(function (dataUrl) {
        return post('/api/appearance', { image: dataUrl });
      }).then(function (value) {
        background = value.background || '';
        paintBackground();
        say('背景图已更新。');
      }).catch(function (error) { say(error.message, true); });
    });

    function open() {
      mask.hidden = false;
      paintChips();
      say('');
      mask.querySelector('.k2-x').focus();
      fetch('/api/appearance').then(function (response) { return response.json(); }).then(function (value) {
        background = (value && value.background) || '';
        paintBackground();
      }).catch(function () { /* 服务没起来时保持纯色 */ });
    }
    function close() {
      mask.hidden = true;
      trigger.focus();
    }
    trigger.addEventListener('click', open);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !mask.hidden) { event.stopPropagation(); close(); }
    }, true);

    fetch('/api/appearance').then(function (response) { return response.json(); }).then(function (value) {
      background = (value && value.background) || '';
      paintBackground();
    }).catch(function () { /* 服务没起来时保持纯色 */ });

    window.K2Look = { open: open, toDataUrl: toDataUrl, post: post };
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();
})();
