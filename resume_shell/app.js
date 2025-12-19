(() => {
  const GRADIO_URL = "http://127.0.0.1:7860";
  const LS_KEY = "resume_shell_sidebar_width";
  const LS_COLLAPSE = "resume_shell_sidebar_collapsed";

  const sidebar = document.getElementById("sidebar");
  const dragHandle = document.getElementById("dragHandle");
  const toggleBtn = document.getElementById("toggleBtn");
  const toggleIcon = document.getElementById("toggleIcon");
  const frame = document.getElementById("gradioFrame");
  const reloadBtn = document.getElementById("reloadBtn");
  const openBtn = document.getElementById("openBtn");
  const dot = document.getElementById("dot");
  const statusText = document.getElementById("statusText");
  const statusHint = document.getElementById("statusHint");

  function clamp(n, min, max){ return Math.max(min, Math.min(max, n)); }

  function getSidebarLimits(){
    const styles = getComputedStyle(document.documentElement);
    const min = parseInt(styles.getPropertyValue("--sidebarMin"), 10) || 220;
    const max = parseInt(styles.getPropertyValue("--sidebarMax"), 10) || 520;
    return {min, max};
  }

  function setSidebarWidth(px){
    const {min, max} = getSidebarLimits();
    const w = clamp(px, min, max);
    sidebar.style.width = w + "px";
    localStorage.setItem(LS_KEY, String(w));
  }

  function setCollapsed(collapsed){
    if (collapsed){
      sidebar.classList.add("collapsed");
      toggleIcon.textContent = "⟩";
      localStorage.setItem(LS_COLLAPSE, "1");
    } else {
      sidebar.classList.remove("collapsed");
      toggleIcon.textContent = "⟨";
      localStorage.setItem(LS_COLLAPSE, "0");
      // restore width if present
      const saved = parseInt(localStorage.getItem(LS_KEY) || "", 10);
      if (saved) setSidebarWidth(saved);
    }
  }

  // init width
  const savedW = parseInt(localStorage.getItem(LS_KEY) || "", 10);
  if (savedW) setSidebarWidth(savedW);

  // init collapsed
  const savedC = localStorage.getItem(LS_COLLAPSE);
  if (savedC === "1") setCollapsed(true);

  // drag to resize
  let dragging = false;

  function onMove(e){
    if (!dragging) return;
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    // sidebar width is clientX (since sidebar starts at 0)
    setSidebarWidth(clientX);
  }

  function stopDrag(){
    dragging = false;
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", stopDrag);
    window.removeEventListener("touchmove", onMove);
    window.removeEventListener("touchend", stopDrag);
  }

  function startDrag(e){
    if (sidebar.classList.contains("collapsed")) return;
    dragging = true;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", stopDrag);
    window.addEventListener("touchmove", onMove, {passive:false});
    window.addEventListener("touchend", stopDrag);
    e.preventDefault?.();
  }

  dragHandle.addEventListener("mousedown", startDrag);
  dragHandle.addEventListener("touchstart", startDrag, {passive:false});

  // toggle collapse
  toggleBtn.addEventListener("click", () => {
    setCollapsed(!sidebar.classList.contains("collapsed"));
  });

  // actions
  reloadBtn.addEventListener("click", () => {
    try { frame.contentWindow.location.reload(); }
    catch { frame.src = GRADIO_URL; }
  });

  openBtn.addEventListener("click", () => {
    window.open(GRADIO_URL, "_blank");
  });

  // status check (very lightweight)
  async function ping(){
    try{
      // no-cors fetch cannot read status, but success indicates reachable.
      await fetch(GRADIO_URL, {mode:"no-cors"});
      dot.classList.remove("bad"); dot.classList.add("ok");
      statusText.textContent = "已连接到 Gradio";
      statusHint.textContent = "右侧若空白，通常是 Gradio 未启动或端口不同。";
    }catch(e){
      dot.classList.remove("ok"); dot.classList.add("bad");
      statusText.textContent = "未连接（请先启动 Gradio）";
      statusHint.textContent = "请确认：python3 app_sections.py 并在 127.0.0.1:7860 运行。";
    }
  }

  ping();
  setInterval(ping, 4000);
})();