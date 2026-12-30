let products = [];
let cart = JSON.parse(localStorage.getItem('nexus-cart') || '[]');
let category = 'all';
let signupMode = false;
localStorage.removeItem('nexus-session');
let session = null;

async function api(url, options = {}) {
    let response;
    try {
        response = await fetch(url, {
            ...options, headers: { ...options.headers, 'X-Nexus': '1' }
        });
        if (response.status >= 500 ||
            (response.headers?.get && !response.headers.get('content-type')?.includes('application/json'))) {
            throw new Error();
        }
    } catch {
        const detail = 'Service unavailable. Check order status before retrying.';
        return {ok: false, status: 503, json: async () => ({detail, message: detail})};
    }
    if (response.status === 401 && session) {
        session = null;
        location.reload();
    }
    return response;
}

function downloadLogs() {
    location.assign('/api/admin/agent-logs/download');
}

// Only parse assistant output. Keep raw HTML and remote image loading disabled.
const assistantMarkdown = globalThis.markdownit?.({ html: false, breaks: true })
    .disable('image');
if (assistantMarkdown) {
    assistantMarkdown.validateLink = url => /^https?:\/\//i.test(url);
    assistantMarkdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
        tokens[index].attrSet('target', '_blank');
        tokens[index].attrSet('rel', 'noopener noreferrer');
        return renderer.renderToken(tokens, index, options);
    };
}

function appendChat(chat, role, message) {
    const bubble = document.createElement(role === 'bot' ? 'div' : 'p');
    bubble.className = role;
    if (role === 'bot' && assistantMarkdown && globalThis.DOMPurify?.isSupported) {
        bubble.innerHTML = DOMPurify.sanitize(assistantMarkdown.render(String(message)), {
            ALLOWED_TAGS: ['p','a','br','hr','em','strong','s','pre','code','blockquote',
                'ol','ul','li','h1','h2','h3','h4','h5','h6','table','thead','tbody','tr','th','td'],
            ALLOWED_ATTR: ['href','rel','target','start'],
            ALLOW_DATA_ATTR: false
        });
    } else {
        bubble.textContent = message;
    }
    chat.appendChild(bubble);
}


const categoryNames = {
    all: 'All',
    CAT001: 'Mobiles',
    CAT002: 'Computers',
    CAT003: 'Audio',
    CAT004: 'Home',
    CAT005: 'Wearables',
    CAT006: 'Gaming',
    CAT007: 'Accessories',
    CAT008: 'More'
};

const money = (amount) =>
    new Intl.NumberFormat('en-IN', {
        style: 'currency',
        currency: 'INR',
        maximumFractionDigits: 0
    }).format(amount);

function headers() {
    return { 'Content-Type': 'application/json' };
}

async function load() {
    const current = await api('/api/auth/session');
    if (current.ok) session = await current.json();
    const response = await api('/api/products');
    if (!response.ok) return alert((await response.json()).detail);
    products = await response.json();
    cart = cart.flatMap(({product_id, qty}) => {
        const product = products.find(p => p.product_id === product_id);
        return product && Number.isInteger(qty) && qty > 0 ? [{...product, qty}] : [];
    });

    renderCategories();
    renderProducts();
    renderCart();
    renderSession();
}

function imageUrl(value) {
    try {
        const url = new URL(value);
        if (url.origin === 'https://images.unsplash.com' && !url.username && !url.password)
            return url.origin + url.pathname;
    } catch {}
    return '/static/missing.svg';
}

function renderSession() {
    const accountButton = document.querySelector('#accountButton');
    const adminPanel = document.querySelector('#adminPanel');
    const opsDashboard = document.querySelector('#opsDashboard');
    const isAdmin = session && session.role === 'admin';

    if (session) {
        accountButton.textContent = 'Hello, ' + session.user_id;
        const label = document.createElement('b');
        label.textContent = 'My Account · Sign out';
        accountButton.append(document.createElement('br'), label);
        accountButton.onclick = logout;
        adminPanel.style.display = isAdmin ? 'flex' : 'none';
        opsDashboard.style.display = isAdmin ? 'block' : 'none';

        if (isAdmin) {
            loadAdminData();
        }
        startNotificationPolling();
        return;
    }

    accountButton.innerHTML = 'Hello, sign in<br><b>My Account</b>';
    accountButton.onclick = openAuth;
    adminPanel.style.display = 'none';
    opsDashboard.style.display = 'none';
    startNotificationPolling();
}

function renderCategories() {
    const categories = document.querySelector('#categories');

    categories.replaceChildren(...Object.entries(categoryNames).map(([id, name]) => {
        const button = document.createElement('button');
        button.className = category === id ? 'selected' : '';
        button.textContent = name;
        button.addEventListener('click', () => setCategory(id));
        return button;
    }));
}

function setCategory(id) {
    category = id;
    renderCategories();
    renderProducts();
}

function renderProducts() {
    const query = document.querySelector('#searchInput').value.toLowerCase();

    const filteredProducts = products.filter((product) => {
        const matchesCategory = category === 'all' || product.category_id === category;
        const searchableText = `${product.product_name} ${product.brand}`.toLowerCase();
        return matchesCategory && searchableText.includes(query);
    });

    document.querySelector('#products').innerHTML =
        filteredProducts
            .map((product) => {
                const discount = Math.round(
                    (1 - product.discount_price / product.price) * 100
                );

                return `
                    <article class="product">
                        <div class="product-img">
                            <img
                                src="${escapeHtml(imageUrl(product.image_url))}?auto=format&fit=crop&w=500&q=80"
                                alt="${escapeHtml(product.product_name)}"
                            >
                        </div>
                        <span class="tag">${discount}% OFF</span>
                        <h3>${escapeHtml(product.product_name)}</h3>
                        <span class="brand-name">${escapeHtml(product.brand)}</span>
                        <span class="rating">★ ${escapeHtml(product.rating)} (${escapeHtml(product.total_reviews)})</span>
                        <div class="price">
                            ${money(product.discount_price)}
                            <del>${money(product.price)}</del>
                        </div>
                        <button class="add" data-action="add" data-key="${escapeHtml(product.product_id)}">+</button>
                    </article>
                `;
            })
            .join('') || '<p>No products matched your search.</p>';
}

function add(id) {
    const product = products.find((item) => item.product_id === id);
    const cartItem = cart.find((item) => item.product_id === id);

    if (cartItem) {
        cartItem.qty += 1;
    } else {
        cart.push({ ...product, qty: 1 });
    }

    saveCart();
    renderCart();
}

function applyCartAddition({product_id, stock}) {
    const product = products.find(p => p.product_id === product_id);
    const current = cart.find(p => p.product_id === product_id);
    if (!product || !Number.isInteger(stock) || stock <= (current?.qty || 0)) return false;
    const previous = cart;
    cart = current ? cart.map(item => item === current ? {...item, qty:item.qty+1} : item)
                   : [...cart, {...product, qty:1}];
    try {
        saveCart();
    } catch {
        cart = previous;
        return false;
    }
    renderCart();
    return true;
}

function saveCart() {
    localStorage.setItem('nexus-cart', JSON.stringify(cart));
}

function renderCart() {
    const itemCount = cart.reduce((total, item) => total + item.qty, 0);
    const totalPrice = cart.reduce(
        (total, item) => total + item.qty * item.discount_price,
        0
    );

    document.querySelector('#cartCount').textContent = itemCount;
    document.querySelector('#total').textContent = money(totalPrice);

    document.querySelector('#cartItems').innerHTML = cart.length
        ? cart
              .map(
                  (item) => `
                    <div class="cart-item">
                        <img
                            src="${escapeHtml(imageUrl(item.image_url))}?auto=format&fit=crop&w=150&q=70"
                            alt="${escapeHtml(item.product_name)}"
                        >
                        <div>
                            <b>${escapeHtml(item.product_name)}</b>
                            <small>${escapeHtml(item.qty)} × ${money(item.discount_price)}</small>
                            <button data-action="removeItem" data-key="${escapeHtml(item.product_id)}">Remove</button>
                        </div>
                    </div>
                `
              )
              .join('')
        : '<p style="color:#687181;margin-top:35px">Your bag is waiting for something lovely.</p>';
}

function removeItem(id) {
    cart = cart.filter((item) => item.product_id !== id);
    saveCart();
    renderCart();
}

function toggleCart() {
    document.querySelector('#cart').classList.toggle('open');
    document.querySelector('#shade').classList.toggle('show');
}

async function checkout() {
    if (!session) {
        openAuth();
        return;
    }

    if (!cart.length) {
        return;
    }

    const total = cart.reduce(
        (sum, item) => sum + item.qty * item.discount_price,
        0
    );

    const items = cart.map(({product_id, qty}) => ({product_id, qty}));
    const signature = JSON.stringify([session.user_id, items, total]);
    let pending;
    try {
        pending = JSON.parse(localStorage.getItem('nexus-pending'));
    } catch {
        localStorage.removeItem('nexus-pending');
    }
    if (pending?.signature !== signature) {
        pending = {signature, id: crypto.randomUUID()};
        localStorage.setItem('nexus-pending', JSON.stringify(pending));
    }
    const response = await api('/api/checkout', {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({ items, total: total.toFixed(2), request_id: pending.id })
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.detail);
        return;
    }

    localStorage.removeItem('nexus-pending');
    document.querySelector('#paymentText').textContent =
        `Order ${data.order_id} · Transaction ${data.transaction_id} is successful.`;
    document.querySelector('#paymentModal').classList.add('show');

    cart = [];
    saveCart();
    renderCart();
    toggleCart();
}

function closePayment() {
    document.querySelector('#paymentModal').classList.remove('show');
}

function openAuth() {
    document.querySelector('#authModal').classList.add('show');
    document.querySelector('#authError').textContent = '';
}

function closeAuth() {
    document.querySelector('#authModal').classList.remove('show');
}

function switchAuth() {
    signupMode = !signupMode;
    document.querySelector('#authPassword').minLength = signupMode ? 10 : 4;

    document.querySelector('#authTitle').textContent = signupMode
        ? 'Create your account'
        : 'Sign in';
    document.querySelector('#authHint').textContent = signupMode
        ? 'Use a password of at least 10 characters.'
        : 'Access your orders, cart and shopping assistant.';
    document.querySelector('#authSubmit').textContent = signupMode
        ? 'Create account →'
        : 'Sign in →';
    document.querySelector('#switchAuth').textContent = signupMode
        ? 'Already have an account? Sign in'
        : 'New to Nexus? Create an account';
}

async function submitAuth(event) {
    event.preventDefault();

    const mode = signupMode ? 'signup' : 'login';
    const response = await api(`/api/auth/${mode}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            user_id: document.querySelector('#authId').value,
            password: document.querySelector('#authPassword').value
        })
    });

    const data = await response.json();

    if (!response.ok) {
        document.querySelector('#authError').textContent = data.detail;
        return;
    }

    session = data;

    closeAuth();
    renderSession();
}

async function logout() {
    const result = await api('/api/auth/logout', { method: 'POST' });
    if (result.ok) location.reload();
    else alert('Sign out failed. Please retry.');
}

async function createAdmin(event) {
    event.preventDefault();

    const response = await api('/api/admin/create', {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({
            user_id: document.querySelector('#newAdminId').value,
            password: document.querySelector('#newAdminPass').value
        })
    });

    const data = await response.json();
    const result = document.querySelector('#adminResult');
    result.textContent = response.ok ? data.message : data.detail;

    if (response.ok) {
        event.target.reset();
    }
}

let ordersCache = [], logsCache = [];
let loadingAdmin = false;

function localDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('en-IN', {
        day:'numeric', month:'short', hour:'numeric', minute:'2-digit'
    });
}

async function loadAdminData(ordersOnly = false) {
    if (session?.role !== 'admin' || (ordersOnly && loadingAdmin)) return;
    loadingAdmin = true;
    const notice = document.querySelector('#adminNotice');
    async function read(name) {
        const response = await api('/api/admin/' + name);
        if (!response.ok) throw new Error(name);
        return response.json();
    }
    try {
        [ordersCache, tickets] = await Promise.all([read('monitoring'), read('escalations')]);
        filterTickets();
        filterOrders();
        document.querySelector('#lastSync').textContent = 'MariaDB - Updated ' + new Date().toLocaleTimeString();
        if (!ordersOnly) {
            const [files, logs] = await Promise.all([read('knowledge'), read('agent-logs')]);
            renderKnowledge(files);
            logsCache = logs;
            filterLogs();
            notice.textContent = '';
        }
    } catch {
        notice.textContent = 'Could not refresh dashboard. Please retry.';
    } finally {
        loadingAdmin = false;
    }
}

setInterval(() => {
    if (session?.role === 'admin' && !document.hidden && !document.activeElement.closest('#monitoringRows, #ticketRows')) {
        loadAdminData(true);
    }
}, 15000);

let tickets = [];

function downloadEscalations() {
    location.assign('/api/admin/escalations/download');
}

function filterTickets() {
    const query = document.querySelector('#ticketSearch').value.trim().toLowerCase();
    const status = document.querySelector('#ticketFilter').value;
    const rows = document.querySelector('#ticketRows');
    rows.replaceChildren();
    document.querySelector('#ticketCount').textContent =
        tickets.filter(t => t.status === 'open').length + ' open';
    for (const ticket of tickets) {
        if (status && status !== ticket.status) continue;
        const {id, user_id, refund_order, product_names, total, message, created_at} = ticket;
        if (![id, user_id, refund_order, product_names, message].join(' ').toLowerCase().includes(query)) continue;
        const row = document.createElement('div');
        row.className = 'order-line ticket';
        const info = document.createElement('div');
        const title = document.createElement('b');
        title.textContent = [refund_order || '#' + id, user_id, product_names, total == null ? '' : money(total)]
            .filter(Boolean).join(' ? ');
        const reason = document.createElement('p');
        reason.textContent = message;
        const time = document.createElement('small');
        time.textContent = localDate(created_at) + ' ? ' + ticket.status;
        info.append(title, reason, time);
        row.append(info);
        if (ticket.status === 'open') {
            const actions = document.createElement('div');
            actions.className = 'ticket-actions';
            for (const [label, decision] of [['Approve','approved'], ['Reject','rejected']]) {
                const button = document.createElement('button');
                button.textContent = label;
                button.addEventListener('click', async () => {
                    if (!confirm(label + ' request #' + id + ' for ' + user_id + '? This will notify the customer.')) return;
                    for (const control of actions.children) control.disabled = true;
                    const response = await api('/api/admin/escalations/' + id, {
                        method: 'POST', headers: headers(), body: JSON.stringify({status: decision})
                    });
                    const data = await response.json();
                    document.querySelector('#ticketNotice').textContent = response.ok
                        ? 'Request ' + decision + '. Customer notified.' + (data.synced ? '' : ' CSV update pending. Close the file and retry sync.')
                        : data.detail;
                    for (const control of actions.children) control.disabled = false;
                    await loadAdminData();
                });
                actions.append(button);
            }
            row.append(actions);
        }
        rows.append(row);
    }
    if (!rows.childElementCount) rows.textContent = 'No matching requests.';
}

function filterOrders() {
    const query = document.querySelector('#orderSearch').value.trim().toLowerCase();
    const status = document.querySelector('#orderFilter').value;
    const rows = ordersCache.filter(o => (!status || o.status === status)
        && (o.order_id + ' ' + o.user_id).toLowerCase().includes(query));
    document.querySelector('#orderCount').textContent = rows.length + ' of ' + ordersCache.length;
    renderMonitoring(rows);
}

function renderMonitoring(rows) {
    const statuses = ['Shipping', 'Out of stock', 'Waiting for stock', 'Dispatch', 'Delivered'];
    document.querySelector('#monitoringRows').innerHTML = rows.map(order => `
        <div class="order-line">
            <div><b>${escapeHtml(order.order_id)}</b>
            <small>${escapeHtml(order.user_id)} &middot; ${localDate(order.updated_at)}</small></div>
            <select data-action="setOrderStatus" aria-label="Status of ${escapeHtml(order.order_id)}"
                    data-key="${escapeHtml(order.order_id)}" data-status="${escapeHtml(order.status)}">
                ${statuses.map(status => `<option ${status === order.status ? 'selected' : ''}>${status}</option>`).join('')}
            </select>
        </div>`).join('') || '<p class="empty-list">No matching orders.</p>';
}

function renderKnowledge(knowledge) {
    document.querySelector('#knowledgeRows').innerHTML = knowledge.length
        ? knowledge
              .map((item) => {
                  const preview = `${item.content.slice(0, 130)}${
                      item.content.length > 130 ? '…' : ''
                  }`;

                  return `
                    <div class="knowledge-item">
                        <div class="knowledge-file-icon">TXT</div>
                        <div class="knowledge-file-copy">
                            <b>${escapeHtml(item.filename)}</b>
                            <small>${escapeHtml(preview)}</small>
                        </div>
                        <button
                            class="knowledge-delete"
                            data-action="deleteKnowledge" data-key="${escapeHtml(item.filename)}"
                            aria-label="Delete ${escapeHtml(item.filename)}"
                        >
                            Delete
                        </button>
                    </div>
                `;
              })
              .join('')
        : '<div class="knowledge-empty">No knowledge files yet.</div>';
}

function filterLogs() {
    const query = document.querySelector('#logSearch').value.trim().toLowerCase();
    const role = document.querySelector('#logFilter').value;
    const limit = document.querySelector('#logLimit').value;
    const matches = logsCache.filter(log => (!role || log.role === role) &&
        [log.user_id,log.query,log.reply,log.source].join(' ').toLowerCase().includes(query));
    const visible = limit === 'all' ? matches : matches.slice(0, Number(limit));
    document.querySelector('#logCount').textContent = visible.length + ' of ' + matches.length;
    renderAgentLogs(visible);
}

function renderAgentLogs(logs) {
    document.querySelector('#agentLogs').innerHTML = logs.map(log => `
        <details class="activity-line">
            <summary><span>${escapeHtml(log.user_id)}<small>${log.role === 'admin' ? 'Admin' : 'Customer'}</small></span>
              <b>${escapeHtml(log.query)}</b><small class="log-source">${escapeHtml(log.source || '')}</small>
              <time>${localDate(log.created_at)}</time></summary>
            <div><strong>Question</strong><p>${escapeHtml(log.query)}</p>
            <strong>Assistant</strong><p>${escapeHtml(log.reply)}</p></div>
        </details>`).join('') || '<p class="empty-list">No matching activity.</p>';
}

async function syncIndex() {
    const status = document.querySelector('#indexStatus');
    status.textContent = 'Updating ChromaDB...';
    try {
        const response = await api('/api/admin/knowledge/sync', {method:'POST'});
        status.textContent = (await response.json()).message || 'Index sync failed.';
    } catch {
        status.textContent = 'Index sync failed. Please retry.';
    }
}

async function uploadKnowledge(event) {
    event.preventDefault();

    const input = document.querySelector('#knowledgeUpload');
    const file = input.files[0];

    if (!file) {
        return;
    }

    const form = new FormData();
    form.append('file', file);

    const progress = document.querySelector('#indexStatus');
    progress.textContent = 'Uploading and indexing...';
    const response = await api('/api/admin/knowledge/upload', {
        method: 'POST',

        body: form
    });

    const data = await response.json();

    if (!response.ok) {
        progress.textContent = data.detail || 'Upload failed.';
        return;
    }

    progress.textContent = data.message;
    event.target.reset();
    document.querySelector('#uploadName').textContent = 'No file selected';
    loadAdminData();
}

async function setOrderStatus(id, status) {
    const response = await api(`/api/admin/monitoring/${id}`, {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({ status })
    });

    if (!response.ok) {
        const data = await response.json();
        alert(data.detail);
    }

    loadAdminData();
}

async function deleteKnowledge(name) {
    if (!confirm(`Delete ${name}?`)) {
        return;
    }

    const response = await api(
        `/api/admin/knowledge/${encodeURIComponent(name)}`,
        {
            method: 'DELETE',
            headers: headers()
        }
    );

    const result = await response.json();
    document.querySelector('#indexStatus').textContent = result.message || result.detail;
    loadAdminData();
}

function toggleAI() {
    document.querySelector('#aiBox').classList.toggle('show');
}

async function askAI(event) {
    event.preventDefault();

    const input = document.querySelector('#aiInput');
    const chat = document.querySelector('#chat');
    const message = input.value.trim();

    if (!message) {
        return;
    }

    if (!session) {
        appendChat(chat, 'bot', 'Please sign in first so I can securely access your orders and personalised tools.');
        chat.scrollTop = chat.scrollHeight;
        openAuth();
        return;
    }

    appendChat(chat, 'user', message);
    input.value = '';

    try {
        const response = await api('/api/assistant', {
            method: 'POST',
            headers: headers(),
            body: JSON.stringify({ message })
        });

        const data = await response.json();
        const reply = response.ok
            ? data.reply
            : data.detail || 'I could not process that request.';

        if (response.ok && data.cart_add && !applyCartAddition(data.cart_add)) {
            appendChat(chat, 'bot', 'I could not add this item. Please check your cart and available stock.');
        } else {
            appendChat(chat, 'bot', reply);
        }
    } catch {
        appendChat(chat, 'bot', 'I cannot reach the Nexus assistant right now. Please try again.');
    }

    chat.scrollTop = chat.scrollHeight;
}


let notificationTimer = null;

function startNotificationPolling() {
    if (notificationTimer) {
        clearInterval(notificationTimer);
    }

    if (!session || session.role === 'admin') {
        notificationTimer = null;
        return;
    }

    loadNotifications();
    notificationTimer = setInterval(loadNotifications, 5000);
}

async function loadNotifications() {
    if (!session || session.role === 'admin') {
        return;
    }

    try {
        const response = await api('/api/notifications', {
            headers: headers()
        });
        if (!response.ok) {
            return;
        }

        const notifications = await response.json();
        const unread = notifications.filter(
            (item) => String(item.is_read).toLowerCase() === 'false'
        );

        unread.forEach((item) => showNotification(item.message));

        if (unread.length) {
            await api('/api/notifications/read', {
                method: 'POST',
                headers: headers()
            });
        }
    } catch {
        // Notification polling should never interrupt the shopping experience.
    }
}

function showNotification(message) {
    const stack = document.querySelector('#notificationStack');
    if (!stack) {
        return;
    }

    const toast = document.createElement('div');
    toast.className = 'web-notification';
    toast.innerHTML = `
        <span class="web-notification-icon">✦</span>
        <div>
            <b>Order update</b>
            <p></p>
        </div>
        <button aria-label="Dismiss notification">×</button>
    `;

    toast.querySelector("p").textContent = message;
    const dismiss = () => toast.remove();
    toast.querySelector('button').addEventListener('click', dismiss);
    stack.appendChild(toast);
    setTimeout(dismiss, 7000);
}

function escapeHtml(value) {
    return String(value)
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

const knowledgeUpload = document.querySelector('#knowledgeUpload');
knowledgeUpload?.addEventListener('change', (event) => {
    const fileName = event.target.files[0]?.name || 'No file selected';
    document.querySelector('#uploadName').textContent = fileName;
});

document.querySelector('#searchInput').addEventListener('input', renderProducts);

document.addEventListener('click', ({target}) => {
    const button = target.closest('button[data-action]');
    if (!button) return;
    const {action, key} = button.dataset;
    if (action === 'add') add(key);
    if (action === 'removeItem') removeItem(key);
    if (action === 'deleteKnowledge') deleteKnowledge(key);
});
document.addEventListener('change', ({target}) => {
    if (target.dataset.action === 'setOrderStatus') {
        setOrderStatus(target.dataset.key, target.value);
    }
});

for (const [event, handler] of [
    ['change', filterLogs],
    ['change', filterOrders],
    ['click', checkout],
    ['click', closeAuth],
    ['click', closePayment],
    ['click', downloadLogs],
    ['click', downloadEscalations],
    ['input', filterTickets],
    ['change', filterTickets],
    ['click', loadAdminData],
    ['click', switchAuth],
    ['click', syncIndex],
    ['click', toggleAI],
    ['click', toggleCart],
    ['input', filterLogs],
    ['input', filterOrders],
    ['submit', askAI],
    ['submit', createAdmin],
    ['submit', submitAuth],
    ['submit', uploadKnowledge],
]) {
    for (const node of document.querySelectorAll('[data-' + event + '="' + handler.name + '"]')) {
        node.addEventListener(event, (e) => event === 'submit' ? handler(e) : handler());
    }
}

load();
