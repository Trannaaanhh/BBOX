/* BlackBerry Box v2 Client — Strict ES5 for BB10 10.3.3 / Android 4.3 Via Browser
 * Uses only: var, function, XMLHttpRequest, JSON.parse.
 * NO let/const, arrow functions, fetch, Promise, class, or template literals.
 */
(function () {
  'use strict';

  var cfg = window.BBBOX_CONFIG || {};
  var pollIntervalMs = cfg.pollIntervalMs || 2500;
  var gameMode = !!cfg.gameMode;
  var activeMouse = cfg.activeMouse || 'atk_r1';
  var outputLabel = cfg.outputLabel || 'OUTPUT';

  var statsTimer = null;
  var isPolling = false;
  var isSwitchingMouse = false;
  var isSwitchingOutput = false;
  var activeActions = 0;
  var skipNextPoll = false;
  var mouseErrTimer = null;
  var outputErrTimer = null;
  var fitTimer = null;
  var orientTimer1 = null;
  var orientTimer2 = null;
  var connState = null;
  var lastGameModeUI = null;

  // Cached DOM references (looked up once at startup)
  var elRoot = document.getElementById('deck-root');
  var elClockBox = document.getElementById('clock-box');
  var elStatsBox = document.getElementById('stats-box');
  var elGridBox = document.getElementById('grid-box');
  var elGifStage = document.getElementById('gif-stage');
  var elDeckGif = document.getElementById('deckGif');
  var elSideDock = document.getElementById('side-dock');

  var elCpuVal = document.getElementById('st-cpu-val');
  var elCpuSub = document.getElementById('st-cpu-sub');
  var elGpuVal = document.getElementById('st-gpu-val');
  var elGpuSub = document.getElementById('st-gpu-sub');
  var elRamVal = document.getElementById('st-ram-val');
  var elRamSub = document.getElementById('st-ram-sub');
  var elNetVal = document.getElementById('st-net-val');
  var elNetSub = document.getElementById('st-net-sub');
  var elBatVal = document.getElementById('st-bat-val');
  var elBatSub = document.getElementById('st-bat-sub');

  var elConnDot = document.getElementById('conn-dot');
  var elClockTime = document.getElementById('clock-time');
  var elClockDate = document.getElementById('clock-date');
  var elOutputBtn = document.getElementById('output-btn');
  var elOutputText = document.getElementById('output-btn-text');
  var elMouseBtn = document.getElementById('mouse-btn');
  var elMouseText = document.getElementById('mouse-btn-text');
  var elGameBtn = document.getElementById('game-mode-btn');
  var elGameText = document.getElementById('game-mode-text');
  var elGrid = document.getElementById('action-grid');

  var lastText = {};
  var lastStyle = {};
  var gridRows = [];
  var lockableButtons = [];
  var payloadCacheOn = {};
  var payloadCacheOff = {};
  var PAYLOAD_MOUSE_ON = '{"id":"switch_mouse","game_mode":true}';
  var PAYLOAD_MOUSE_OFF = '{"id":"switch_mouse","game_mode":false}';
  var PAYLOAD_OUTPUT_ON = '{"id":"switch_output","game_mode":true}';
  var PAYLOAD_OUTPUT_OFF = '{"id":"switch_output","game_mode":false}';
  var PAYLOAD_GAME_ON = '{"enabled":true}';
  var PAYLOAD_GAME_OFF = '{"enabled":false}';

  /* ---------- Fast DOM & class helpers ---------- */
  function setText(key, el, value) {
    if (!el || lastText[key] === value) {
      return;
    }
    lastText[key] = value;
    if (el.firstChild && el.firstChild.nodeType === 3) {
      el.firstChild.nodeValue = value;
    } else {
      el.textContent = value;
    }
  }

  function setStyle(key, el, prop, value) {
    if (!el || lastStyle[key] === value) {
      return;
    }
    lastStyle[key] = value;
    el.style[prop] = value;
  }

  function hasClass(el, cls) {
    if (!el) {
      return false;
    }
    return (' ' + el.className + ' ').indexOf(' ' + cls + ' ') !== -1;
  }

  function addClass(el, cls) {
    if (!el || hasClass(el, cls)) {
      return;
    }
    el.className = el.className ? el.className + ' ' + cls : cls;
  }

  function removeClass(el, cls) {
    if (!el || !hasClass(el, cls)) {
      return;
    }
    var parts = el.className.split(' ');
    var kept = [];
    var i;
    for (i = 0; i < parts.length; i += 1) {
      if (parts[i] && parts[i] !== cls) {
        kept.push(parts[i]);
      }
    }
    el.className = kept.join(' ');
  }

  function pad2(n) {
    return n < 10 ? '0' + n : '' + n;
  }

  function pulseKey(btn) {
    addClass(btn, 'key-pulse');
    setTimeout(function () {
      removeClass(btn, 'key-pulse');
    }, 110);
  }

  /* ---------- Instant Touch Handler (kills 300ms delay & prevents double-fire) ---------- */
  function bindInstantButton(btn, handler) {
    if (!btn) {
      return;
    }
    var lastTouchTime = 0;
    var releaseTimer = null;

    function clearPressedLater(delay) {
      if (releaseTimer !== null) {
        clearTimeout(releaseTimer);
      }
      releaseTimer = setTimeout(function () {
        removeClass(btn, 'is-pressed');
        releaseTimer = null;
      }, delay);
    }

    function onTouchStart(e) {
      if (e && e.preventDefault) {
        e.preventDefault();
      }
      lastTouchTime = new Date().getTime();
      addClass(btn, 'is-pressed');
      handler(btn);
      clearPressedLater(110);
    }

    function onTouchEnd() {
      if (releaseTimer !== null) {
        clearTimeout(releaseTimer);
        releaseTimer = null;
      }
      removeClass(btn, 'is-pressed');
    }

    function onClick() {
      var now = new Date().getTime();
      if (now - lastTouchTime < 480) {
        return;
      }
      addClass(btn, 'is-pressed');
      handler(btn);
      clearPressedLater(110);
    }

    if (btn.addEventListener) {
      btn.addEventListener('touchstart', onTouchStart, false);
      btn.addEventListener('touchend', onTouchEnd, false);
      btn.addEventListener('touchcancel', onTouchEnd, false);
      btn.addEventListener('click', onClick, false);
    } else {
      btn.onclick = onClick;
    }
  }

  /* ---------- Android 4.3-safe XHR helper ---------- */
  function xhrRequest(method, url, body, timeoutMs, onDone) {
    var xhr = new XMLHttpRequest();
    var finished = false;
    var timer = null;

    function finish(ok, status, text) {
      if (finished) {
        return;
      }
      finished = true;
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
      onDone(ok, status, text);
    }

    try {
      xhr.open(method, url, true);
      if (body !== null) {
        xhr.setRequestHeader('Content-Type', 'application/json');
      }
      xhr.timeout = timeoutMs;
    } catch (e) {
      finish(false, 0, '');
      return;
    }

    xhr.onreadystatechange = function () {
      if (xhr.readyState !== 4) {
        return;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        finish(true, xhr.status, xhr.responseText || '');
      } else {
        finish(false, xhr.status, xhr.responseText || '');
      }
    };

    xhr.onerror = function () {
      finish(false, 0, '');
    };

    xhr.ontimeout = function () {
      finish(false, 0, '');
    };

    timer = setTimeout(function () {
      try {
        xhr.abort();
      } catch (e) {}
      finish(false, 0, '');
    }, timeoutMs + 50);

    try {
      xhr.send(body);
    } catch (e) {
      finish(false, 0, '');
    }
  }

  /* ---------- Connection Status Dot ONLY (no text nodes) ---------- */
  function setConnOnline(isOnline) {
    if (!elConnDot || connState === isOnline) {
      return;
    }
    connState = isOnline;
    if (isOnline) {
      removeClass(elConnDot, 'dot-err');
      addClass(elConnDot, 'dot-ok');
    } else {
      removeClass(elConnDot, 'dot-ok');
      addClass(elConnDot, 'dot-err');
    }
  }

  /* ---------- Mouse Label Sync ---------- */
  function mouseLabel(key) {
    return key === 'm348' ? 'M348' : 'ATK R1';
  }

  function renderMouseButton(text, modeClass) {
    if (!elMouseBtn) {
      return;
    }
    removeClass(elMouseBtn, 'mouse-busy');
    removeClass(elMouseBtn, 'mouse-err');
    if (modeClass) {
      addClass(elMouseBtn, modeClass);
    }
    setText('mouse', elMouseText, text);
  }

  /* ---------- Audio Output Label ---------- */
  function renderOutputButton(text, modeClass) {
    if (!elOutputBtn) {
      return;
    }
    removeClass(elOutputBtn, 'output-busy');
    removeClass(elOutputBtn, 'output-err');
    if (modeClass) {
      addClass(elOutputBtn, modeClass);
    }
    setText('output', elOutputText, text);
  }

  /* ---------- Game Mode ---------- */
  function applyGameModeUI() {
    if (lastGameModeUI === gameMode) {
      return;
    }
    lastGameModeUI = gameMode;
    if (gameMode) {
      addClass(elGameBtn, 'game-active');
      setText('game', elGameText, 'GAME ON');
    } else {
      removeClass(elGameBtn, 'game-active');
      setText('game', elGameText, 'GAME OFF');
    }

    var i;
    for (i = 0; i < lockableButtons.length; i += 1) {
      if (gameMode) {
        addClass(lockableButtons[i], 'is-locked');
      } else {
        removeClass(lockableButtons[i], 'is-locked');
      }
    }
  }

  function stopStatsPolling() {
    if (statsTimer !== null) {
      clearTimeout(statsTimer);
      statsTimer = null;
    }
  }

  function scheduleNextPoll(delayMs) {
    stopStatsPolling();
    if (gameMode) {
      return;
    }
    statsTimer = setTimeout(fetchStats, delayMs);
  }

  function toggleGameMode() {
    var prev = gameMode;
    gameMode = !gameMode;
    applyGameModeUI();

    if (gameMode) {
      stopStatsPolling();
    }

    var payload = gameMode ? PAYLOAD_GAME_ON : PAYLOAD_GAME_OFF;
    xhrRequest('POST', '/api/game_mode', payload, 1800, function (ok) {
      if (ok) {
        setConnOnline(true);
        if (!gameMode) {
          fetchStats();
        }
      } else {
        setConnOnline(false);
        gameMode = prev;
        applyGameModeUI();
        if (!gameMode) {
          scheduleNextPoll(pollIntervalMs);
        }
      }
    });
  }

  /* ---------- Formatters ---------- */
  function formatRate(kbps) {
    var kbs = (Number(kbps) || 0) / 8.0;
    if (kbs >= 1024) {
      return (kbs / 1024).toFixed(1) + ' MB/s';
    }
    return Math.round(kbs) + ' KB/s';
  }

  function updateStatsDOM(d) {
    if (typeof d.cpu_percent !== 'undefined') {
      setText('cpuv', elCpuVal, Math.round(d.cpu_percent) + '%');
    }
    setText('cpus', elCpuSub, (d.cpu_temp !== null && typeof d.cpu_temp !== 'undefined') ? (d.cpu_temp + '\u00B0C') : '--\u00B0C');

    if (d.gpu_percent !== null && typeof d.gpu_percent !== 'undefined') {
      setText('gpuv', elGpuVal, d.gpu_percent + '%');
    } else {
      setText('gpuv', elGpuVal, '--%');
    }
    var gTemp = (d.gpu_temp !== null && typeof d.gpu_temp !== 'undefined') ? (d.gpu_temp + '\u00B0C') : '--\u00B0C';
    var gPow = (d.gpu_power !== null && typeof d.gpu_power !== 'undefined') ? (d.gpu_power + 'W') : '--W';
    setText('gpus', elGpuSub, gTemp + '\u00B7' + gPow);

    if (d.ram_used_gb !== null && typeof d.ram_used_gb !== 'undefined') {
      setText('ramv', elRamVal, Number(d.ram_used_gb).toFixed(1) + 'G');
    }
    if (d.ram_total_gb !== null && typeof d.ram_total_gb !== 'undefined') {
      setText('rams', elRamSub, '/' + d.ram_total_gb + 'G');
    }

    var downStr = d.net_down_str ? d.net_down_str : formatRate(d.net_down_kbps);
    var upStr = d.net_up_str ? d.net_up_str : formatRate(d.net_up_kbps);
    setText('netv', elNetVal, downStr);
    var pingTxt = (d.ping_ms !== null && typeof d.ping_ms !== 'undefined') ? (d.ping_ms + 'ms') : '--ms';
    setText('nets', elNetSub, '\u2191' + upStr + '\u00B7' + pingTxt);

    if (d.battery && typeof d.battery.percent !== 'undefined') {
      setText('batv', elBatVal, d.battery.percent + '%');
      setText('bats', elBatSub, d.battery.plugged ? 'AC' : 'BAT');
    } else {
      setText('batv', elBatVal, '--%');
      setText('bats', elBatSub, '--');
    }

    if (d.active_mouse && !isSwitchingMouse && mouseErrTimer === null) {
      activeMouse = d.active_mouse;
      renderMouseButton(mouseLabel(activeMouse), '');
    }
  }

  /* ---------- Stats Polling ---------- */
  function fetchStats() {
    if (gameMode || isPolling) {
      return;
    }
    if (document.hidden || activeActions > 0 || skipNextPoll) {
      skipNextPoll = false;
      scheduleNextPoll(pollIntervalMs);
      return;
    }

    isPolling = true;
    xhrRequest('GET', '/api/stats', null, 1500, function (ok, status, text) {
      isPolling = false;
      if (ok) {
        try {
          var data = JSON.parse(text);
          updateStatsDOM(data);
          setConnOnline(true);
        } catch (e) {
          setConnOnline(false);
        }
      } else {
        setConnOnline(false);
      }
      scheduleNextPoll(pollIntervalMs);
    });
  }

  /* ---------- Action Execution ---------- */
  function sendAction(btn) {
    var actionId = btn.getAttribute('data-id');
    var isSafe = btn.getAttribute('data-safe') === 'true';
    if (!actionId) {
      return;
    }
    if (gameMode && !isSafe) {
      return;
    }

    pulseKey(btn);
    skipNextPoll = true;
    activeActions += 1;

    var payload = gameMode ? payloadCacheOn[actionId] : payloadCacheOff[actionId];
    xhrRequest('POST', '/api/action', payload, 1800, function (ok) {
      if (activeActions > 0) {
        activeActions -= 1;
      }
      setConnOnline(ok);
    });
  }

  function handleSwitchMouse() {
    if (isSwitchingMouse) {
      return;
    }
    if (mouseErrTimer !== null) {
      clearTimeout(mouseErrTimer);
      mouseErrTimer = null;
    }

    isSwitchingMouse = true;
    skipNextPoll = true;
    activeActions += 1;
    renderMouseButton('SWITCHING...', 'mouse-busy');

    var payload = gameMode ? PAYLOAD_MOUSE_ON : PAYLOAD_MOUSE_OFF;
    xhrRequest('POST', '/api/action', payload, 5500, function (ok, status, text) {
      isSwitchingMouse = false;
      if (activeActions > 0) {
        activeActions -= 1;
      }

      var res = null;
      try {
        res = JSON.parse(text);
      } catch (e) {
        res = null;
      }

      if (ok && res && res.ok) {
        setConnOnline(true);
        if (res.active_mouse) {
          activeMouse = res.active_mouse;
        }
        renderMouseButton(mouseLabel(activeMouse), '');
      } else {
        if (!status) {
          setConnOnline(false);
        }
        var errTxt = (res && res.error && res.error.indexOf('Admin') !== -1) ? 'ERR: ADMIN' : 'ERR: MOUSE';
        renderMouseButton(errTxt, 'mouse-err');
        mouseErrTimer = setTimeout(function () {
          mouseErrTimer = null;
          renderMouseButton(mouseLabel(activeMouse), '');
        }, 2500);
      }
    });
  }

  function handleSwitchOutput() {
    if (isSwitchingOutput) {
      return;
    }
    if (outputErrTimer !== null) {
      clearTimeout(outputErrTimer);
      outputErrTimer = null;
    }

    isSwitchingOutput = true;
    skipNextPoll = true;
    activeActions += 1;
    renderOutputButton('SWITCHING...', 'output-busy');

    var payload = gameMode ? PAYLOAD_OUTPUT_ON : PAYLOAD_OUTPUT_OFF;
    xhrRequest('POST', '/api/action', payload, 3500, function (ok, status, text) {
      isSwitchingOutput = false;
      if (activeActions > 0) {
        activeActions -= 1;
      }

      var res = null;
      try {
        res = JSON.parse(text);
      } catch (e) {
        res = null;
      }

      if (ok && res && res.ok) {
        setConnOnline(true);
        if (res.output_label) {
          outputLabel = res.output_label;
        }
        renderOutputButton(outputLabel, '');
      } else {
        if (!status) {
          setConnOnline(false);
        }
        var errTxt = 'ERR: OUTPUT';
        if (res && res.output_label) {
          outputLabel = res.output_label;
        }
        if (res && res.error) {
          if (res.error.indexOf('thứ 2') !== -1) {
            errTxt = 'NO 2ND OUT';
          } else if (res.error.indexOf('không kết nối') !== -1) {
            errTxt = 'DISCONNECTED';
          }
        }
        renderOutputButton(errTxt, 'output-err');
        outputErrTimer = setTimeout(function () {
          outputErrTimer = null;
          renderOutputButton(outputLabel, '');
        }, 2500);
      }
    });
  }

  /* ---------- Digital Clock (client-side) ---------- */
  function updateClock() {
    var now = new Date();
    setText('clkt', elClockTime, pad2(now.getHours()) + ':' + pad2(now.getMinutes()) + ':' + pad2(now.getSeconds()));
    setText('clkd', elClockDate, pad2(now.getDate()) + '.' + pad2(now.getMonth() + 1) + '.' + now.getFullYear());
  }

  /* ---------- Exact Dual-Orientation Layout Fitter (BB10 / Android 4.3 safe) ---------- */
  function setRowHeights(gridH) {
    var innerH = gridH - 8;
    if (innerH < 60) {
      innerH = 60;
    }
    var rowH = Math.floor(innerH / 3) + 'px';
    var i;
    for (i = 0; i < gridRows.length; i += 1) {
      setStyle('rowH' + i, gridRows[i], 'height', rowH);
    }
  }

  function fitLayout() {
    var vw = window.innerWidth || document.documentElement.clientWidth || 0;
    var vh = window.innerHeight || document.documentElement.clientHeight || 0;
    if (!vw || !vh || !elRoot) {
      return;
    }

    var isLandscape = (vw >= vh);
    if (isLandscape) {
      if (!hasClass(document.body, 'is-landscape')) {
        removeClass(document.body, 'is-portrait');
        addClass(document.body, 'is-landscape');
      }
    } else {
      if (!hasClass(document.body, 'is-portrait')) {
        removeClass(document.body, 'is-landscape');
        addClass(document.body, 'is-portrait');
      }
    }

    // Lock root/body/html strictly to visible pixels (only write when changed)
    var vwPx = vw + 'px';
    var vhPx = vh + 'px';
    setStyle('htmlW', document.documentElement, 'width', vwPx);
    setStyle('htmlH', document.documentElement, 'height', vhPx);
    setStyle('bodyW', document.body, 'width', vwPx);
    setStyle('bodyH', document.body, 'height', vhPx);
    setStyle('rootW', elRoot, 'width', vwPx);
    setStyle('rootH', elRoot, 'height', vhPx);

    if (isLandscape) {
      var leftW = Math.round(vw * 0.72);
      var rightW = vw - leftW;
      var leftWPx = leftW + 'px';
      var rightWPx = rightW + 'px';
      var topH = Math.max(elStatsBox.offsetHeight, elClockBox.offsetHeight, 50);
      var topHPx = topH + 'px';

      setStyle('stL', elStatsBox, 'left', '0px');
      setStyle('stT', elStatsBox, 'top', '0px');
      setStyle('stW', elStatsBox, 'width', leftWPx);
      setStyle('stH', elStatsBox, 'height', topHPx);

      setStyle('ckL', elClockBox, 'left', leftWPx);
      setStyle('ckT', elClockBox, 'top', '0px');
      setStyle('ckW', elClockBox, 'width', rightWPx);
      setStyle('ckH', elClockBox, 'height', topHPx);

      var bodyH = vh - topH;
      if (bodyH < 100) {
        bodyH = 100;
      }

      setStyle('grL', elGridBox, 'left', '0px');
      setStyle('grT', elGridBox, 'top', topHPx);
      setStyle('grW', elGridBox, 'width', leftWPx);
      setStyle('grH', elGridBox, 'height', bodyH + 'px');
      setRowHeights(bodyH);

      setStyle('dkL', elSideDock, 'left', leftWPx);
      setStyle('dkR', elSideDock, 'right', 'auto');
      setStyle('dkB', elSideDock, 'bottom', '0px');
      setStyle('dkW', elSideDock, 'width', rightWPx);

      var dockH = elSideDock.offsetHeight || 0;
      var gifH = bodyH - dockH;
      if (gifH < 44) {
        setStyle('gfD', elGifStage, 'display', 'none');
      } else {
        setStyle('gfD', elGifStage, 'display', 'block');
        setStyle('gfL', elGifStage, 'left', leftWPx);
        setStyle('gfT', elGifStage, 'top', topHPx);
        setStyle('gfW', elGifStage, 'width', rightWPx);
        setStyle('gfH', elGifStage, 'height', gifH + 'px');
        setStyle('gfLH', elGifStage, 'lineHeight', (gifH - 4) + 'px');
        setStyle('gifMH', elDeckGif, 'maxHeight', (gifH - 8) + 'px');
      }
    } else {
      // Portrait mode: Clock -> Stats -> 3x3 Grid -> GIF (monotonic leftover) -> Bottom Dock (50/50 row)
      setStyle('ckL', elClockBox, 'left', '0px');
      setStyle('ckT', elClockBox, 'top', '0px');
      setStyle('ckW', elClockBox, 'width', vwPx);
      setStyle('ckH', elClockBox, 'height', 'auto');
      var pClockH = elClockBox.offsetHeight || 48;

      setStyle('stL', elStatsBox, 'left', '0px');
      setStyle('stT', elStatsBox, 'top', pClockH + 'px');
      setStyle('stW', elStatsBox, 'width', vwPx);
      setStyle('stH', elStatsBox, 'height', 'auto');
      var pStatsH = elStatsBox.offsetHeight || 46;

      setStyle('dkL', elSideDock, 'left', '0px');
      setStyle('dkR', elSideDock, 'right', 'auto');
      setStyle('dkB', elSideDock, 'bottom', '0px');
      setStyle('dkW', elSideDock, 'width', vwPx);
      var pDockH = elSideDock.offsetHeight || 86;

      var availH = vh - pClockH - pStatsH - pDockH;
      if (availH < 120) {
        availH = 120;
      }

      // Monotonic split: allocate up to 114px for GIF when availH >= 356, else give 100% to 3x3 grid
      var pGifH = 0;
      if (availH >= 356) {
        pGifH = Math.min(114, availH - 296);
        if (pGifH < 56) {
          pGifH = 0;
        }
      }
      var gridTarget = availH - pGifH;

      setStyle('grL', elGridBox, 'left', '0px');
      setStyle('grT', elGridBox, 'top', (pClockH + pStatsH) + 'px');
      setStyle('grW', elGridBox, 'width', vwPx);
      setStyle('grH', elGridBox, 'height', gridTarget + 'px');
      setRowHeights(gridTarget);

      if (pGifH >= 56) {
        setStyle('gfD', elGifStage, 'display', 'block');
        setStyle('gfL', elGifStage, 'left', '0px');
        setStyle('gfT', elGifStage, 'top', (pClockH + pStatsH + gridTarget) + 'px');
        setStyle('gfW', elGifStage, 'width', vwPx);
        setStyle('gfH', elGifStage, 'height', pGifH + 'px');
        setStyle('gfLH', elGifStage, 'lineHeight', (pGifH - 4) + 'px');
        setStyle('gifMH', elDeckGif, 'maxHeight', (pGifH - 8) + 'px');
      } else {
        setStyle('gfD', elGifStage, 'display', 'none');
      }
    }
  }

  function scheduleResizeFit() {
    if (fitTimer !== null) {
      clearTimeout(fitTimer);
    }
    fitTimer = setTimeout(function () {
      fitTimer = null;
      try {
        window.scrollTo(0, 0);
      } catch (e) {}
      fitLayout();
    }, 100);
  }

  function onOrientationChange() {
    if (orientTimer1 !== null) {
      clearTimeout(orientTimer1);
    }
    if (orientTimer2 !== null) {
      clearTimeout(orientTimer2);
    }
    orientTimer1 = setTimeout(function () {
      orientTimer1 = null;
      try {
        window.scrollTo(0, 0);
      } catch (e) {}
      fitLayout();
    }, 150);
    orientTimer2 = setTimeout(function () {
      orientTimer2 = null;
      try {
        window.scrollTo(0, 0);
      } catch (e) {}
      fitLayout();
    }, 450);
  }

  /* ---------- Init ---------- */
  function initGrid() {
    if (!elGrid) {
      return;
    }
    var children = elGrid.childNodes;
    var j;
    for (j = 0; j < children.length; j += 1) {
      if (children[j].nodeType === 1 && hasClass(children[j], 'btn-row')) {
        gridRows.push(children[j]);
      }
    }
    var buttons = elGrid.getElementsByTagName('button');
    var i;
    var btn;
    var actionId;
    for (i = 0; i < buttons.length; i += 1) {
      btn = buttons[i];
      actionId = btn.getAttribute('data-id');
      if (actionId) {
        payloadCacheOn[actionId] = '{"id":"' + actionId + '","game_mode":true}';
        payloadCacheOff[actionId] = '{"id":"' + actionId + '","game_mode":false}';
      }
      if (btn.getAttribute('data-safe') !== 'true') {
        lockableButtons.push(btn);
      }
      bindInstantButton(btn, sendAction);
    }
  }

  if (window.addEventListener) {
    window.addEventListener('resize', scheduleResizeFit, false);
    window.addEventListener('orientationchange', onOrientationChange, false);
  }

  if (document.addEventListener && typeof document.hidden !== 'undefined') {
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden && !gameMode) {
        fetchStats();
      }
    }, false);
  }

  initGrid();
  bindInstantButton(elGameBtn, toggleGameMode);
  bindInstantButton(elMouseBtn, handleSwitchMouse);
  bindInstantButton(elOutputBtn, handleSwitchOutput);

  applyGameModeUI();
  renderMouseButton(mouseLabel(activeMouse), '');
  renderOutputButton(outputLabel, '');
  updateClock();
  setInterval(updateClock, 1000);
  fitLayout();

  if (!gameMode) {
    fetchStats();
  }
})();
