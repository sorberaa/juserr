(() => {
  const tg = window.Telegram?.WebApp;
  const screen = document.querySelector("#screen");
  const toastNode = document.querySelector("#toast");
  const app = {
    data: null,
    tab: "shops",
    detailShop: null,
    comments: [],
    chat: [],
    tapSequence: 0,
    lastTapSequence: 0,
    admin: null,
  };

  tg?.ready();
  tg?.expand();
  tg?.setHeaderColor?.("#07080c");
  tg?.setBackgroundColor?.("#07080c");

  const fmt = (value) => Number(value || 0).toLocaleString("ru-RU");
  const safeUrl = (value) => {
    if (!value) return "";
    try {
      const url = new URL(value, window.location.href);
      return ["https:", "http:"].includes(url.protocol) ? url.href : "";
    } catch (_) { return ""; }
  };
  const safe = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
  const currentUserId = () => app.data?.user?.id;

  async function api(path, options = {}) {
    const initData = tg?.initData;
    if (!initData) throw new Error("Откройте приложение через Telegram");
    const response = await fetch(path, {
      ...options,
      headers: {
        Authorization: `tma ${initData}`,
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
    if (!response.ok) {
      const message = await response.text();
      throw new Error(message || `Ошибка ${response.status}`);
    }
    return response.json();
  }

  function toast(message) {
    toastNode.textContent = message;
    toastNode.classList.add("show");
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => toastNode.classList.remove("show"), 2300);
  }

  function setUser(user) {
    app.data.user = user;
    document.querySelector("#header-coins").textContent = fmt(user.coins);
  }

  function shopCard(shop, index) {
    const mediaUrl = safeUrl(shop.media);
    const cover = mediaUrl
      ? `<img src="${safe(mediaUrl)}" alt="" loading="lazy" onerror="this.remove()">`
      : "";
    return `
      <article class="shop-card" data-shop="${shop.id}">
        <div class="shop-cover">
          ${index < 3 ? `<span class="rank-badge">#${index + 1}</span>` : ""}
          ${cover}
          <button class="favorite-button ${shop.favorite ? "selected" : ""}" data-favorite="${shop.id}" aria-label="Избранное">${shop.favorite ? "♥" : "♡"}</button>
        </div>
        <div class="shop-info">
          <h3>${safe(shop.name)}</h3>
          <div class="shop-meta">♥ ${fmt(shop.likes)} лайков ${shop.cities ? `· ${safe(shop.cities.split(",")[0])}` : ""}</div>
        </div>
      </article>`;
  }

  function renderShops() {
    const shops = app.data.shops || [];
    const top = [...shops].sort((a, b) => b.likes - a.likes).slice(0, 3);
    const tasks = app.data.tasks || [];
    screen.innerHTML = `
      <section class="hero-banner">
        <div class="hero-content">
          <h1><span>JUSERR</span><br>PLATFORM</h1>
          <p>МАГАЗИНЫ · РЕЙТИНГИ · ТАПАЛКА · ПРИЗЫ</p>
          <p class="countries">Украина · Молдова · Польша · Казахстан · Германия</p>
        </div>
      </section>
      <div class="section-heading"><h2>ТОП-${top.length || 3}</h2><button class="text-button" data-open-rating>Весь рейтинг →</button></div>
      <section class="shop-grid">${top.length ? top.map(shopCard).join("") : '<div class="empty-state">Магазины скоро появятся</div>'}</section>
      <div class="section-heading"><h2>МАГАЗИНЫ</h2><span class="shop-meta">${shops.length} в каталоге</span></div>
      <section class="shop-grid">${shops.length ? shops.map((shop, index) => shopCard(shop, index)).join("") : ""}</section>
      <div class="section-heading"><h2>ЗАДАНИЯ</h2><span class="shop-meta">${tasks.length} доступно</span></div>
      <section class="panel">${tasks.map((task) => `<div class="list-row"><span><b>${safe(task.title)}</b><small class="profile-id">${safe(task.description)}</small></span><button class="text-button" data-claim="${task.id}" ${task.completed ? "disabled" : ""}>${task.completed ? "✅" : `+${fmt(task.reward)} ◆`}</button></div>`).join("") || '<div class="empty-state">Заданий пока нет</div>'}</section>
      ${shops.length ? "" : '<button class="secondary-button" data-open-clicker>🔥 Перейти в кликер</button>'}`;
  }

  function renderClicker() {
    const user = app.data.user;
    const capByLevel = [3000, 3500, 4000, 4500, 5000, 5500, 6000, 6500, 7000, 7500][user.energy_level - 1] || 3000;
    const energyCosts = [0,5000,10000,25000,50000,100000,1000000,2000000,5000000,10000000];
    const tapCosts = [0,10000,100000,500000,1000000];
    const energyPercent = Math.min(100, Math.max(0, (user.energy / capByLevel) * 100));
    screen.innerHTML = `
      <section class="clicker-screen">
        <div class="coin-total" id="coin-total">${fmt(user.coins)}</div>
        <p class="coin-label">ГРИВНАКОИН</p>
        <p class="coin-rate">1000 ГривнаКоин = 1 грн · За тап +${user.tap_power}</p>
        <button class="tap-target" id="tap-target" aria-label="Тапать">
          <span class="tap-art"><span class="mascot">J</span></span>
        </button>
        <div class="panel energy-panel">
          <div class="energy-row"><span>⚡ Энергия · уровень ${user.energy_level}</span><span>${fmt(user.energy)} / ${fmt(capByLevel)}</span></div>
          <div class="energy-track"><div class="energy-fill" style="width:${energyPercent}%"></div></div>
          <div class="upgrade-row">
            <button class="upgrade-chip" data-upgrade="energy" ${user.energy_level >= 10 ? "disabled" : ""}>⚡ Энергия · ${user.energy_level >= 10 ? "MAX" : `${fmt(energyCosts[user.energy_level])} ◆`}</button>
            <button class="upgrade-chip" data-upgrade="taps" ${user.tap_level >= 5 ? "disabled" : ""}>👆 Сила тапа · ${user.tap_level >= 5 ? "MAX" : `${fmt(tapCosts[user.tap_level])} ◆`}</button>
          </div>
        </div>
      </section>`;
  }

  function renderProfile() {
    const user = app.data.user;
    const avatar = user.avatar
      ? `<img class="avatar" src="${safe(user.avatar)}" alt="">`
      : `<div class="avatar">${safe((user.first_name || "J").slice(0, 1).toUpperCase())}</div>`;
    screen.innerHTML = `
      <h1 class="page-title">Мой профиль</h1>
      <section class="panel">
        <div class="profile-head">${avatar}<div><div class="profile-name">${safe(user.first_name || user.username || "Игрок")}</div><div class="profile-id">ID ${user.id}${user.username ? ` · @${safe(user.username)}` : ""}</div></div></div>
        <div class="stats-grid">
          <div class="stat-card"><span class="stat-value">${fmt(user.coins)}</span><span class="stat-label">Баланс коинов</span></div>
          <div class="stat-card"><span class="stat-value">${fmt(user.refs)}</span><span class="stat-label">Приглашено друзей</span></div>
          <div class="stat-card"><span class="stat-value">${fmt(user.today_taps)}</span><span class="stat-label">Тапов сегодня</span></div>
          <div class="stat-card"><span class="stat-value">${fmt(user.month_taps)}</span><span class="stat-label">Тапов за месяц</span></div>
          <div class="stat-card"><span class="stat-value">${fmt(user.total_taps)}</span><span class="stat-label">Всего тапов</span></div>
          <div class="stat-card"><span class="stat-value">${user.tap_level}/5</span><span class="stat-label">Уровень силы тапа</span></div>
        </div>
        <div class="button-row">
          <button class="primary-button" data-copy-ref>Пригласить · +2500</button>
          <button class="secondary-button" data-open-rating>🏆 Рейтинг</button>
        </div>
      </section>
      <div class="section-heading"><h2>ИЗБРАННОЕ</h2></div>
      <section class="shop-grid">${(app.data.shops || []).filter((shop) => shop.favorite).map((shop, i) => shopCard(shop, i)).join("") || '<div class="empty-state">Пока ничего не добавлено</div>'}
      </section>
      ${app.data.is_admin ? '<div class="section-heading"><h2>УПРАВЛЕНИЕ</h2></div><button class="secondary-button" data-admin>👑 Кабинет администратора</button>' : ""}`;
  }

  function renderChat() {
    const messages = app.chat || [];
    screen.innerHTML = `
      <h1 class="page-title">Общий чат</h1>
      <section class="chat-list" id="chat-list">
        ${messages.map((message) => `<div class="chat-message ${message.mine ? "mine" : ""}">${safe(message.text)}<small>Анонимно · ${safe(message.created_at || "")}</small></div>`).join("") || '<div class="empty-state">Здесь пока тихо. Напиши первым 👋</div>'}
      </section>
      <form class="chat-form" id="chat-form"><input name="text" maxlength="500" placeholder="Напиши сообщение…" autocomplete="off" required><button aria-label="Отправить">➤</button></form>`;
    const list = document.querySelector("#chat-list");
    if (list) list.scrollTop = list.scrollHeight;
  }

  function renderShopDetail(shop) {
    app.detailShop = shop;
    const cover = safeUrl(shop.banner) || safeUrl(shop.media);
    screen.innerHTML = `
      <button class="text-button" data-back>← Назад к магазинам</button>
      ${cover ? `<img class="shop-detail-cover" src="${safe(cover)}" alt="">` : '<div class="shop-detail-cover"></div>'}
      <h1 class="shop-detail-title">${safe(shop.name)}</h1>
      <p class="shop-detail-text">${safe(shop.description || "Описание не добавлено.")}</p>
      <p class="shop-detail-text">📍 ${safe(shop.cities || "Города не указаны")}<br>❤️ ${fmt(shop.likes)} лайков</p>
      ${safeUrl(shop.website) ? `<a class="shop-detail-link" href="${safe(safeUrl(shop.website))}" target="_blank" rel="noopener">Открыть сайт ↗</a>` : ""}
      <div class="button-row">
        <button class="secondary-button" data-like="${shop.id}">${shop.liked ? "♥" : "♡"} Нравится</button>
        <button class="secondary-button" data-favorite="${shop.id}">${shop.favorite ? "★" : "☆"} В избранное</button>
      </div>
      <div class="section-heading"><h2>ОТЗЫВЫ</h2></div>
      <section class="panel" id="comments">${app.comments.map((item) => `<div class="comment-item"><b>${safe(item.name)}</b>${safe(item.text)}</div>`).join("") || '<div class="empty-state">Комментариев пока нет</div>'}</section>
      <form class="comment-form" id="comment-form"><input name="text" maxlength="500" placeholder="Оставить комментарий…" required><button>Отправить</button></form>`;
  }

  function renderRating() {
    const rows = app.data.rating || [];
    screen.innerHTML = `
      <button class="text-button" data-back>← Назад</button>
      <h1 class="page-title">Рейтинг игроков</h1>
      <div class="panel">${rows.map((row, i) => `<div class="list-row"><span>${i < 3 ? ["🥇", "🥈", "🥉"][i] : `${i + 1}.`} ${safe(row.name)}</span><b>${fmt(row.coins)} ◆</b></div>`).join("") || '<div class="empty-state">Рейтинг пока пуст</div>'}</div>
      <div class="section-heading"><h2>ПО РЕФЕРАЛАМ</h2></div>
      <div class="panel">${[...rows].sort((a, b) => (b.refs || 0) - (a.refs || 0)).map((row, i) => `<div class="list-row"><span>${i + 1}. ${safe(row.name)}</span><b>${fmt(row.refs || 0)} друзей</b></div>`).join("")}</div>`;
  }

  function renderAdmin(data) {
    const stats = data.stats;
    screen.innerHTML = `
      <button class="text-button" data-back>← В профиль</button>
      <h1 class="page-title">Кабинет администратора</h1>
      <div class="stats-grid">
        <div class="stat-card"><span class="stat-value">${fmt(stats.users)}</span><span class="stat-label">Пользователей</span></div>
        <div class="stat-card"><span class="stat-value">${fmt(stats.coins)}</span><span class="stat-label">Коинов в системе</span></div>
        <div class="stat-card"><span class="stat-value">${fmt(stats.taps)}</span><span class="stat-label">Всего тапов</span></div>
        <div class="stat-card"><span class="stat-value">${fmt(stats.withdrawals)}</span><span class="stat-label">Заявок на вывод</span></div>
      </div>
      <div class="section-heading"><h2>ДОБАВИТЬ МАГАЗИН</h2></div>
      <form class="panel admin-form" id="admin-shop-form">
        <input name="name" placeholder="Название" maxlength="160" required>
        <textarea name="description" placeholder="Описание" maxlength="1000" required></textarea>
        <input name="cities" placeholder="Города через запятую">
        <input name="website" placeholder="Ссылка на сайт">
        <input name="media" placeholder="Фото или видео URL">
        <input name="banner" placeholder="Баннер URL">
        <button class="primary-button">Добавить магазин</button>
      </form>
      <div class="section-heading"><h2>ДОБАВИТЬ ЗАДАНИЕ</h2></div>
      <form class="panel admin-form" id="admin-task-form">
        <input name="title" placeholder="Название задания" maxlength="160" required>
        <textarea name="description" placeholder="Что нужно сделать" maxlength="1000" required></textarea>
        <input name="reward" type="number" min="1" placeholder="Награда в коинах" required>
        <input name="channel" placeholder="Канал для проверки, например @channel">
        <button class="primary-button">Добавить задание</button>
      </form>
      ${data.can_manage_admins ? `
      <div class="section-heading"><h2>АДМИНИСТРАТОРЫ</h2></div>
      <section class="panel">
        <form class="admin-form" id="admin-add-admin-form">
          <input name="user_id" type="number" min="1" step="1" placeholder="Telegram ID нового админа" required>
          <button class="primary-button">Добавить администратора</button>
        </form>
        ${(data.admins || []).map((userId) => `<div class="list-row"><span>Telegram ID</span><b>${safe(userId)}</b></div>`).join("") || '<div class="empty-state">Администраторов нет</div>'}
      </section>` : ""}
      <div class="section-heading"><h2>АНОНИМНЫЙ ЧАТ · АДМИНУ ВИДНО ID</h2></div>
      <section class="panel">${data.chat.map((message) => `<div class="list-row"><span>${safe(message.text)}</span><b>${message.user_id}</b></div>`).join("") || '<div class="empty-state">Сообщений пока нет</div>'}</section>
      <div class="section-heading"><h2>ПОСЛЕДНИЕ ПОЛЬЗОВАТЕЛИ</h2></div>
      <section class="panel">${data.users.map((user) => `<div class="list-row"><span>${safe(user.first_name || user.username || "Игрок")}<small class="profile-id">ID ${user.user_id} · @${safe(user.username || "—")}</small></span><b>${fmt(user.coins)} ◆</b></div>`).join("")}</section>`;
  }

  function render() {
    document.querySelectorAll(".nav-item").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === app.tab);
    });
    if (app.detailShop) renderShopDetail(app.detailShop);
    else if (app.tab === "shops") renderShops();
    else if (app.tab === "clicker") renderClicker();
    else if (app.tab === "profile") renderProfile();
    else if (app.tab === "chat") renderChat();
    else if (app.tab === "rating") renderRating();
    else if (app.tab === "admin") renderAdmin(app.admin);
    attachActions();
  }

  async function loadComments(shopId) {
    app.comments = await api(`/api/shop/${shopId}/comments`);
  }

  async function openShop(shopId) {
    app.detailShop = app.data.shops.find((shop) => shop.id === shopId);
    if (!app.detailShop) return;
    try { await loadComments(shopId); } catch (error) { toast(error.message); return; }
    render();
  }

  async function openRating() {
    try { app.data.rating = await api("/api/leaderboard"); app.tab = "rating"; render(); }
    catch (error) { toast(error.message); }
  }

  function attachActions() {
    screen.querySelectorAll("[data-shop]").forEach((card) => {
      card.addEventListener("click", (event) => {
        if (event.target.closest("[data-favorite]")) return;
        openShop(Number(card.dataset.shop));
      });
    });
    screen.querySelectorAll("[data-favorite]").forEach((button) => {
      button.addEventListener("click", async (event) => {
        event.stopPropagation();
        await reactShop(Number(button.dataset.favorite), "favorite");
      });
    });
    screen.querySelectorAll("[data-like]").forEach((button) => {
      button.addEventListener("click", () => reactShop(Number(button.dataset.like), "like"));
    });
    screen.querySelectorAll("[data-open-rating]").forEach((button) => button.addEventListener("click", openRating));
    screen.querySelectorAll("[data-open-clicker]").forEach((button) => button.addEventListener("click", () => changeTab("clicker")));
    screen.querySelectorAll("[data-claim]").forEach((button) => button.addEventListener("click", () => claimTask(Number(button.dataset.claim))));
    screen.querySelectorAll("[data-back]").forEach((button) => button.addEventListener("click", () => {
      app.detailShop = null;
      if (app.tab === "admin" || app.tab === "rating") app.tab = "profile";
      else app.tab = "shops";
      render();
    }));
    document.querySelector("#tap-target")?.addEventListener("pointerdown", handleTap);
    document.querySelectorAll("[data-upgrade]").forEach((button) => button.addEventListener("click", () => buyUpgrade(button.dataset.upgrade)));
    document.querySelector("#chat-form")?.addEventListener("submit", sendChat);
    document.querySelector("#comment-form")?.addEventListener("submit", sendComment);
    screen.querySelector("[data-copy-ref]")?.addEventListener("click", copyReferralLink);
    screen.querySelector("[data-admin]")?.addEventListener("click", openAdmin);
    document.querySelector("#admin-shop-form")?.addEventListener("submit", submitAdminShop);
    document.querySelector("#admin-task-form")?.addEventListener("submit", submitAdminTask);
    document.querySelector("#admin-add-admin-form")?.addEventListener("submit", submitAdminAdmin);
  }

  async function reactShop(shopId, action) {
    try {
      const result = await api(`/api/shop/${shopId}/${action}`, { method: "POST" });
      const shop = app.data.shops.find((item) => item.id === shopId);
      if (shop) {
        if (action === "like") { shop.liked = result.active; shop.likes = result.count; }
        else shop.favorite = result.active;
      }
      if (app.detailShop?.id === shopId) Object.assign(app.detailShop, shop);
      toast(action === "like" ? (result.active ? "Лайк поставлен" : "Лайк убран") : (result.active ? "Добавлено в избранное" : "Удалено из избранного"));
      render();
    } catch (error) { toast(error.message); }
  }

  async function handleTap(event) {
    event.preventDefault();
    const sequence = ++app.tapSequence;
    try {
      const result = await api("/api/tap", { method: "POST" });
      if (sequence >= app.lastTapSequence) {
        app.lastTapSequence = sequence;
        setUser(result.user);
        updateClickerStats();
      }
      tg?.HapticFeedback?.impactOccurred?.("light");
    } catch (error) {
      toast(error.message.includes("Not enough energy") ? "Энергия закончилась" : error.message);
    }
  }

  function updateClickerStats() {
    const user = app.data.user;
    const total = document.querySelector("#coin-total");
    if (total) total.textContent = fmt(user.coins);
    const rate = document.querySelector(".coin-rate");
    if (rate) rate.textContent = `1000 ГривнаКоин = 1 грн · За тап +${user.tap_power}`;
    const cap = [3000,3500,4000,4500,5000,5500,6000,6500,7000,7500][user.energy_level - 1] || 3000;
    const row = document.querySelector(".energy-row");
    if (row) row.innerHTML = `<span>⚡ Энергия · уровень ${user.energy_level}</span><span>${fmt(user.energy)} / ${fmt(cap)}</span>`;
    const fill = document.querySelector(".energy-fill");
    if (fill) fill.style.width = `${Math.min(100, Math.max(0, user.energy / cap * 100))}%`;
  }

  async function buyUpgrade(kind) {
    try {
      const result = await api(`/api/upgrade/${kind}`, { method: "POST" });
      setUser(result.user);
      render();
      toast(result.message);
    } catch (error) { toast(error.message); }
  }

  async function claimTask(taskId) {
    try {
      const result = await api(`/api/task/${taskId}/claim`, { method: "POST" });
      setUser(result.user);
      const data = await api("/api/bootstrap");
      app.data.tasks = data.tasks;
      render();
      toast(`Задание выполнено · +${fmt(result.reward)} коинов`);
    } catch (error) { toast(error.message); }
  }

  async function sendChat(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.text;
    const text = input.value.trim();
    if (!text) return;
    try {
      await api("/api/chat", { method: "POST", body: JSON.stringify({ text }) });
      input.value = "";
      app.chat = await api("/api/chat");
      renderChat();
      attachActions();
    } catch (error) { toast(error.message); }
  }

  async function sendComment(event) {
    event.preventDefault();
    const text = event.currentTarget.elements.text.value.trim();
    if (!text || !app.detailShop) return;
    try {
      await api(`/api/shop/${app.detailShop.id}/comments`, { method: "POST", body: JSON.stringify({ text }) });
      await loadComments(app.detailShop.id);
      render();
      toast("Комментарий опубликован");
    } catch (error) { toast(error.message); }
  }

  async function copyReferralLink() {
    const botUsername = app.data?.bot_username;
    if (!botUsername) return toast("Не удалось получить ссылку. Открой приложение из Telegram.");
    const link = `https://t.me/${botUsername}?start=ref${currentUserId()}`;
    try {
      await navigator.clipboard.writeText(link);
      toast("Реферальная ссылка скопирована");
    } catch (_) {
      const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent("Присоединяйся! За приглашение начислим 2500 коинов.")}`;
      tg?.openTelegramLink?.(shareUrl);
      toast("Выберите чат, чтобы отправить ссылку");
    }
  }

  async function openAdmin() {
    try {
      app.admin = await api("/api/admin");
      app.tab = "admin";
      render();
    } catch (error) { toast(error.message); }
  }

  async function submitAdminShop(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    try {
      await api("/api/admin/shop", { method: "POST", body: JSON.stringify(data) });
      app.data.shops = (await api("/api/bootstrap")).shops;
      toast("Магазин добавлен");
      await openAdmin();
    } catch (error) { toast(error.message); }
  }

  async function submitAdminTask(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    data.reward = Number(data.reward);
    try {
      await api("/api/admin/task", { method: "POST", body: JSON.stringify(data) });
      toast("Задание добавлено");
      await openAdmin();
    } catch (error) { toast(error.message); }
  }

  async function submitAdminAdmin(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const userId = Number(new FormData(form).get("user_id"));
    if (!Number.isSafeInteger(userId) || userId <= 0) {
      toast("Укажите корректный Telegram ID");
      return;
    }
    try {
      await api("/api/admin/admins", {
        method: "POST",
        body: JSON.stringify({ user_id: userId }),
      });
      app.admin = await api("/api/admin");
      app.tab = "admin";
      render();
      toast("Администратор добавлен");
    } catch (error) { toast(error.message); }
  }

  function changeTab(tab) {
    app.detailShop = null;
    app.tab = tab;
    if (tab === "chat") api("/api/chat").then((messages) => { app.chat = messages; render(); }).catch((error) => toast(error.message));
    render();
  }

  document.querySelectorAll(".nav-item").forEach((button) => {
    button.addEventListener("click", () => changeTab(button.dataset.tab));
  });
  document.querySelector("#open-profile").addEventListener("click", () => changeTab("profile"));
  document.querySelector("#open-rating").addEventListener("click", openRating);

  setInterval(async () => {
    if (app.tab !== "chat" || document.activeElement?.name === "text") return;
    try {
      const messages = await api("/api/chat");
      if (messages.at(-1)?.id !== app.chat.at(-1)?.id) {
        app.chat = messages;
        renderChat();
        attachActions();
      }
    } catch (error) {
      console.error("Could not refresh chat", error);
    }
  }, 5000);

  api("/api/bootstrap").then((data) => {
    app.data = data;
    app.chat = data.chat || [];
    setUser(data.user);
    render();
  }).catch((error) => {
    screen.innerHTML = `<div class="empty-state">Не удалось загрузить приложение.<br><br>${safe(error.message)}<br><br>Откройте Mini App кнопкой в Telegram.</div>`;
  });
})();
