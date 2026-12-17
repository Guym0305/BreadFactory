(function () {
  var body = document.getElementById("product-order");
  if (!body) return;

  var status = document.getElementById("product-order-status");
  var dragged = null;
  var beforeDrag = "";
  var startY = 0;
  var moved = false;
  var timer = null;
  var controller = null;
  var ticket = 0;

  function rows() {
    return Array.prototype.filter.call(body.children, function (row) {
      return row.getAttribute && row.getAttribute("data-product-id");
    });
  }

  function signature() {
    return rows()
      .map(function (row) {
        return row.getAttribute("data-product-id");
      })
      .join(",");
  }

  function setStatus(text, isError) {
    if (!status) return;
    status.hidden = !text;
    status.textContent = text || "";
    status.classList.toggle("banner-error", Boolean(isError));
  }

  function refreshButtons() {
    var list = rows();
    list.forEach(function (row, index) {
      var up = row.querySelector("[data-dir='-1']");
      var down = row.querySelector("[data-dir='1']");
      if (up) up.disabled = index === 0;
      if (down) down.disabled = index === list.length - 1;
    });
  }

  function placeAt(clientY) {
    var hover = null;
    rows().forEach(function (row) {
      if (row === dragged) return;
      var box = row.getBoundingClientRect();
      if (clientY >= box.top && clientY <= box.bottom) hover = row;
    });
    if (!hover) return;
    var box = hover.getBoundingClientRect();
    var before = clientY < box.top + box.height / 2;
    var next = before ? hover : hover.nextSibling;
    if (next !== dragged) body.insertBefore(dragged, next);
  }

  function saveSoon() {
    window.clearTimeout(timer);
    timer = window.setTimeout(save, 200);
  }

  function save() {
    var id = ++ticket;
    if (controller) controller.abort();
    controller = new AbortController();
    setStatus(body.getAttribute("data-saving"), false);
    var data = new FormData();
    data.set("lang", body.getAttribute("data-lang") || "");
    rows().forEach(function (row) {
      data.append("product_id", row.getAttribute("data-product-id"));
    });
    fetch(body.getAttribute("data-action"), {
      method: "POST",
      body: data,
      headers: { Accept: "application/json" },
      signal: controller.signal,
    })
      .then(function (response) {
        if (id !== ticket) return null;
        if (!response.ok) throw new Error("save failed");
        setStatus(body.getAttribute("data-saved"), false);
        return null;
      })
      .catch(function (error) {
        if (!error || error.name === "AbortError" || id !== ticket) return;
        setStatus(body.getAttribute("data-failed"), true);
      });
  }

  function move(row, direction) {
    var list = rows();
    var index = list.indexOf(row);
    var next = index + direction;
    if (index < 0 || next < 0 || next >= list.length) return;
    if (direction < 0) body.insertBefore(row, list[next]);
    else body.insertBefore(list[next], row);
    refreshButtons();
    var focus = row.querySelector(direction < 0 ? "[data-dir='-1']" : "[data-dir='1']");
    if (focus && !focus.disabled) focus.focus();
    else {
      var fallback = row.querySelector(direction < 0 ? "[data-dir='1']" : "[data-dir='-1']");
      if (fallback) fallback.focus();
    }
    saveSoon();
  }

  function finishDrag() {
    if (!dragged) return;
    dragged.classList.remove("is-dragging");
    var changed = moved && signature() !== beforeDrag;
    dragged = null;
    moved = false;
    refreshButtons();
    if (changed) saveSoon();
  }

  body.addEventListener("click", function (event) {
    var button = event.target.closest("[data-dir]");
    if (!button || button.disabled) return;
    var row = button.closest("tr");
    if (!row) return;
    move(row, Number(button.getAttribute("data-dir")));
  });

  body.addEventListener("pointerdown", function (event) {
    var grip = event.target.closest(".order-grip");
    if (!grip || dragged) return;
    var row = grip.closest("tr[data-product-id]");
    if (!row) return;
    dragged = row;
    beforeDrag = signature();
    startY = event.clientY;
    moved = false;
    row.classList.add("is-dragging");
    grip.setPointerCapture(event.pointerId);
    event.preventDefault();
  });

  body.addEventListener("pointermove", function (event) {
    if (!dragged) return;
    if (!moved && Math.abs(event.clientY - startY) < 4) return;
    moved = true;
    placeAt(event.clientY);
  });

  body.addEventListener("pointerup", finishDrag);
  body.addEventListener("pointercancel", finishDrag);

  refreshButtons();
})();
