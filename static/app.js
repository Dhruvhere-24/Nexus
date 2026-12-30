let products = [];
let cart = JSON.parse(localStorage.getItem('nexus-cart') || '[]');
let category = 'all';
let signupMode = false;
localStorage.removeItem('nexus-session');
let session = null;

async function api(url, options = {}) {
    const response = await fetch(url, {
        ...options, headers: { ...options.headers, 'X-Nexus': '1' }
    });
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
    if (role === 'bot' && assistantMarkdown) {
        bubble.innerHTML = assistantMarkdown.render(String(message));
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

function renderSession() {
    const accountButton = document.querySelector('#accountButton');
    const adminPanel = document.querySelector('#adminPanel');
    const opsDashboard = document.querySelector('#opsDashboard');
    const isAdmin = session && session.role === 'admin';

    if (session) {
        accountButton.innerHTML = `Hello, ${escapeHtml(session.user_id)}<br><b>My Account · Sign out</b>`;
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

    categories.innerHTML = Object.entries(categoryNames)
        .map(([id, name]) => {
            const selectedClass = category === id ? 'selected' : '';
            return `<button class="${selectedClass}" onclick="setCategory('${id}')">${name}</button>`;
        })
        .join('');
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
                                src="${escapeHtml(product.image_url)}?auto=format&fit=crop&w=500&q=80"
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
                            src="${escapeHtml(item.image_url)}?auto=format&fit=crop&w=150&q=70"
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

    const response = await api('/api/checkout', {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({ items: cart, total })
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.detail);
        return;
    }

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

async function loadAdminData() {
    if (!session || session.role !== 'admin') {
        return;
    }

    const endpoints = [
        '/api/admin/monitoring',
        '/api/admin/knowledge',
        '/api/admin/agent-logs'
    ];

    const [monitoring, knowledge, logs] = await Promise.all(
        endpoints.map((endpoint) =>
            api(endpoint, { headers: headers() }).then((response) => response.json())
        )
    );

    renderMonitoring(monitoring);
    renderKnowledge(knowledge);
    renderAgentLogs(logs);
}

function renderMonitoring(monitoring) {
    document.querySelector('#monitoringRows').innerHTML = monitoring.length
        ? monitoring
              .map(
                  (order) => `
                    <div class="data-row">
                        <b>${escapeHtml(order.order_id)}</b>
                        <small>${escapeHtml(order.user_id)} · ${escapeHtml(order.updated_at)}</small>
                        <select data-action="setOrderStatus" data-key="${escapeHtml(order.order_id)}">
                            ${[
                                'Shipping',
                                'Out of stock',
                                'Waiting for stock',
                                'Dispatch',
                                'Delivered'
                            ]
                                .map(
                                    (status) => `
                                        <option ${status === order.status ? 'selected' : ''}>
                                            ${status}
                                        </option>
                                    `
                                )
                                .join('')}
                        </select>
                    </div>
                `
              )
              .join('')
        : '<div class="data-row">No orders yet.</div>';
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

function renderAgentLogs(logs) {
    document.querySelector('#agentLogs').innerHTML = logs.length
        ? logs
              .map(
                  (log) => `
                    <div class="data-row">
                        <b>${escapeHtml(log.role)} · ${escapeHtml(log.user_id)}</b>
                        <small>${escapeHtml(log.created_at)}</small>
                        <br>Q: ${escapeHtml(log.query)}
                        <br>A: ${escapeHtml(log.reply)}
                    </div>
                `
              )
              .join('')
        : '<div class="data-row">No agent activity yet.</div>';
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

    const response = await api('/api/admin/knowledge/upload', {
        method: 'POST',

        body: form
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.detail || 'Upload failed.');
        return;
    }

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

async function saveKnowledge(event) {
    event.preventDefault();

    const response = await api('/api/admin/knowledge', {
        method: 'POST',
        headers: headers(),
        body: JSON.stringify({
            filename: document.querySelector('#knowledgeFile').value,
            content: document.querySelector('#knowledgeContent').value
        })
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.detail);
        return;
    }

    event.target.reset();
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

    if (!response.ok) {
        const data = await response.json();
        alert(data.detail);
    }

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

        appendChat(chat, 'bot', reply);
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
            <p>${escapeHtml(message)}</p>
        </div>
        <button aria-label="Dismiss notification">×</button>
    `;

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

load();
