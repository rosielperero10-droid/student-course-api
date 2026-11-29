/* Campus Connect front-end. One file, each page initialises from <body data-page="..."> */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);

  const esc = (v) =>
    String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(url, method = "GET", body) {
    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong. Try again.");
    return data;
  }

  let toastTimer;
  function toast(message, isError = false) {
    const el = $("#toast");
    el.textContent = message;
    el.classList.toggle("error", isError);
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
  }

  const debounce = (fn, ms = 250) => {
    let t;
    return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  };

  /* Shared add/edit dialog logic. Returns { open(item) }. */
  function setupDialog({ onSubmit, title }) {
    const dlg = $("#form-dialog");
    const form = $("form", dlg);
    const err = $(".form-error", form);
    let editing = null;

    $("[data-close]", dlg).addEventListener("click", () => dlg.close());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      err.textContent = "";
      const data = {};
      new FormData(form).forEach((v, k) => (data[k] = v));
      $$checkboxes(form).forEach((cb) => (data[cb.name] = cb.checked));
      try {
        await onSubmit(data, editing);
        dlg.close();
      } catch (ex) {
        err.textContent = ex.message;
      }
    });

    function $$checkboxes(f) { return [...f.querySelectorAll('input[type=checkbox]')]; }

    return {
      open(item = null) {
        editing = item;
        form.reset();
        err.textContent = "";
        $("h2", form).textContent = (item ? "Edit " : "New ") + title;
        if (item) {
          for (const el of form.elements) {
            if (!el.name || !(el.name in item)) continue;
            if (el.type === "checkbox") el.checked = !!item[el.name];
            else el.value = item[el.name];
          }
        }
        dlg.showModal();
        const first = form.querySelector("input,textarea,select");
        if (first) first.focus();
      },
    };
  }

  /* ------------------------------------------------------------ dashboard */
  async function initIndex() {
    try {
      const s = await api("/api/stats");
      for (const k of ["students", "courses", "enrollments", "announcements"]) $("#stat-" + k).textContent = s[k];

      const ann = (await api("/api/announcements")).slice(0, 3);
      $("#home-announcements").innerHTML = ann.length
        ? ann.map(noteHtml(false)).join("")
        : '<p class="empty">No announcements yet.</p>';

      const enr = (await api("/api/enrollments")).slice(0, 5);
      $("#home-enrollments").innerHTML = enr.length
        ? enr.map((e) => `<div class="note"><div class="note-top"><div><h3>${esc(e.full_name)}</h3>
            <span class="when">${esc(e.course_code)} · ${esc(e.course_title)}</span></div>
            <span class="badge ${e.status}">${e.status}</span></div></div>`).join("")
        : '<p class="empty">No enrollments yet.</p>';
    } catch (ex) { toast(ex.message, true); }
  }

  /* ------------------------------------------------------------- students */
  function initStudents() {
    let list = [];
    const rowsEl = $("#rows"), empty = $("#empty");

    const dialog = setupDialog({
      title: "student",
      onSubmit: async (data, editing) => {
        if (editing) await api(`/api/students/${editing.id}`, "PUT", data);
        else await api("/api/students", "POST", data);
        toast(editing ? "Student updated" : "Student added");
        load();
      },
    });

    async function load() {
      try {
        list = await api("/api/students?q=" + encodeURIComponent($("#search").value));
        rowsEl.innerHTML = list.map((s) => `
          <tr>
            <td>${esc(s.student_code)}</td><td><strong>${esc(s.full_name)}</strong></td>
            <td>${esc(s.email)}</td><td>${esc(s.major)}</td><td>Year ${s.year}</td><td>${s.course_count}</td>
            <td class="actions">
              <button class="btn ghost small" data-edit="${s.id}">Edit</button>
              <button class="btn danger small" data-del="${s.id}">Delete</button>
            </td>
          </tr>`).join("");
        empty.hidden = list.length > 0;
      } catch (ex) { toast(ex.message, true); }
    }

    $("#add-btn").addEventListener("click", () => dialog.open());
    $("#search").addEventListener("input", debounce(load));
    rowsEl.addEventListener("click", async (e) => {
      const edit = e.target.closest("[data-edit]"), del = e.target.closest("[data-del]");
      if (edit) dialog.open(list.find((s) => s.id == edit.dataset.edit));
      if (del) {
        const s = list.find((x) => x.id == del.dataset.del);
        if (!confirm(`Delete ${s.full_name}? Their enrollments will be removed too.`)) return;
        try { await api(`/api/students/${s.id}`, "DELETE"); toast("Student deleted"); load(); }
        catch (ex) { toast(ex.message, true); }
      }
    });
    load();
  }

  /* -------------------------------------------------------------- courses */
  function initCourses() {
    let list = [];
    const grid = $("#grid"), empty = $("#empty");

    const dialog = setupDialog({
      title: "course",
      onSubmit: async (data, editing) => {
        if (editing) await api(`/api/courses/${editing.id}`, "PUT", data);
        else await api("/api/courses", "POST", data);
        toast(editing ? "Course updated" : "Course added");
        load();
      },
    });

    async function load() {
      try {
        list = await api("/api/courses?q=" + encodeURIComponent($("#search").value));
        grid.innerHTML = list.map((c) => {
          const pct = Math.min(100, Math.round((c.enrolled / c.capacity) * 100));
          const full = c.enrolled >= c.capacity;
          return `
          <article class="card">
            <span class="code">${esc(c.code)}</span>
            <h3>${esc(c.title)}</h3>
            <p class="meta">${esc(c.instructor)} · ${c.credits} credits</p>
            ${c.description ? `<p class="desc">${esc(c.description)}</p>` : ""}
            <div class="seats ${full ? "full" : ""}"><span style="width:${pct}%"></span></div>
            <div class="seat-label">${c.enrolled} of ${c.capacity} seats taken${full ? " · Full" : ""}</div>
            <div class="card-actions">
              <button class="btn ghost small" data-edit="${c.id}">Edit</button>
              <button class="btn danger small" data-del="${c.id}">Delete</button>
            </div>
          </article>`;
        }).join("");
        empty.hidden = list.length > 0;
      } catch (ex) { toast(ex.message, true); }
    }

    $("#add-btn").addEventListener("click", () => dialog.open());
    $("#search").addEventListener("input", debounce(load));
    grid.addEventListener("click", async (e) => {
      const edit = e.target.closest("[data-edit]"), del = e.target.closest("[data-del]");
      if (edit) dialog.open(list.find((c) => c.id == edit.dataset.edit));
      if (del) {
        const c = list.find((x) => x.id == del.dataset.del);
        if (!confirm(`Delete ${c.code}? All its enrollments will be removed.`)) return;
        try { await api(`/api/courses/${c.id}`, "DELETE"); toast("Course deleted"); load(); }
        catch (ex) { toast(ex.message, true); }
      }
    });
    load();
  }

  /* ----------------------------------------------------------- enrollment */
  function initEnrollment() {
    const rowsEl = $("#rows"), empty = $("#empty"), form = $("#enroll-form"), err = $(".form-error", form);

    async function loadOptions() {
      const [students, courses] = await Promise.all([api("/api/students"), api("/api/courses")]);
      $("#student-select").innerHTML = '<option value="">Choose a student</option>' +
        students.map((s) => `<option value="${s.id}">${esc(s.full_name)} (${esc(s.student_code)})</option>`).join("");
      $("#course-select").innerHTML = '<option value="">Choose a course</option>' +
        courses.map((c) => `<option value="${c.id}">${esc(c.code)} · ${esc(c.title)} (${c.capacity - c.enrolled} seats left)</option>`).join("");
    }

    async function load() {
      try {
        const q = encodeURIComponent($("#search").value), st = $("#status-filter").value;
        const list = await api(`/api/enrollments?q=${q}&status=${st}`);
        rowsEl.innerHTML = list.map((e) => `
          <tr>
            <td><strong>${esc(e.full_name)}</strong><br><small>${esc(e.student_code)}</small></td>
            <td>${esc(e.course_code)} · ${esc(e.course_title)}</td>
            <td><span class="badge ${e.status}">${e.status}</span></td>
            <td>${esc(e.enrolled_at)}</td>
            <td class="actions">
              ${e.status === "enrolled"
                ? `<button class="btn ghost small" data-drop="${e.id}">Drop</button>`
                : `<button class="btn ghost small" data-restore="${e.id}">Re-enroll</button>`}
              <button class="btn danger small" data-del="${e.id}">Remove</button>
            </td>
          </tr>`).join("");
        empty.hidden = list.length > 0;
      } catch (ex) { toast(ex.message, true); }
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      err.textContent = "";
      try {
        await api("/api/enrollments", "POST", {
          student_id: $("#student-select").value,
          course_id: $("#course-select").value,
        });
        toast("Student enrolled");
        form.reset();
        await Promise.all([loadOptions(), load()]);
      } catch (ex) { err.textContent = ex.message; }
    });

    $("#search").addEventListener("input", debounce(load));
    $("#status-filter").addEventListener("change", load);

    rowsEl.addEventListener("click", async (e) => {
      const drop = e.target.closest("[data-drop]"), restore = e.target.closest("[data-restore]"),
        del = e.target.closest("[data-del]");
      try {
        if (drop) { await api(`/api/enrollments/${drop.dataset.drop}`, "PATCH", { status: "dropped" }); toast("Course dropped"); }
        else if (restore) { await api(`/api/enrollments/${restore.dataset.restore}`, "PATCH", { status: "enrolled" }); toast("Student re-enrolled"); }
        else if (del) {
          if (!confirm("Remove this enrollment record permanently?")) return;
          await api(`/api/enrollments/${del.dataset.del}`, "DELETE"); toast("Enrollment removed");
        } else return;
        await Promise.all([loadOptions(), load()]);
      } catch (ex) { toast(ex.message, true); }
    });

    loadOptions().catch((ex) => toast(ex.message, true));
    load();
  }

  /* -------------------------------------------------------- announcements */
  const noteHtml = (withActions) => (a) => `
    <article class="note ${a.pinned ? "pinned" : ""}">
      <div class="note-top">
        <div><h3>${esc(a.title)}</h3><span class="when">${esc(a.created_at)}${a.pinned ? " · Pinned" : ""}</span></div>
        <span class="badge ${esc(a.category)}">${esc(a.category)}</span>
      </div>
      <p>${esc(a.body)}</p>
      ${withActions ? `<div class="card-actions">
        <button class="btn ghost small" data-pin="${a.id}" data-pinned="${a.pinned}">${a.pinned ? "Unpin" : "Pin"}</button>
        <button class="btn danger small" data-del="${a.id}">Delete</button></div>` : ""}
    </article>`;

  function initAnnouncements() {
    const listEl = $("#list"), empty = $("#empty");

    const dialog = setupDialog({
      title: "announcement",
      onSubmit: async (data) => {
        await api("/api/announcements", "POST", data);
        toast("Announcement posted");
        load();
      },
    });

    async function load() {
      try {
        const list = await api("/api/announcements?category=" + encodeURIComponent($("#category-filter").value));
        listEl.innerHTML = list.map(noteHtml(true)).join("");
        empty.hidden = list.length > 0;
      } catch (ex) { toast(ex.message, true); }
    }

    $("#add-btn").addEventListener("click", () => dialog.open());
    $("#category-filter").addEventListener("change", load);
    listEl.addEventListener("click", async (e) => {
      const pin = e.target.closest("[data-pin]"), del = e.target.closest("[data-del]");
      try {
        if (pin) {
          await api(`/api/announcements/${pin.dataset.pin}`, "PATCH", { pinned: pin.dataset.pinned !== "1" });
          load();
        } else if (del) {
          if (!confirm("Delete this announcement?")) return;
          await api(`/api/announcements/${del.dataset.del}`, "DELETE");
          toast("Announcement deleted");
          load();
        }
      } catch (ex) { toast(ex.message, true); }
    });
    load();
  }

  /* ----------------------------------------------------------------- boot */
  document.addEventListener("DOMContentLoaded", () => {
    const toggle = $(".nav-toggle"), nav = $(".site-nav");
    toggle.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open);
    });
    const init = { index: initIndex, students: initStudents, courses: initCourses,
      enrollment: initEnrollment, announcements: initAnnouncements }[document.body.dataset.page];
    if (init) init();
  });
})();
