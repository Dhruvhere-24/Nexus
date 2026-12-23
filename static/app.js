let products = [];
let cart = JSON.parse(localStorage.getItem('nexus-cart') || '[]');
let category = 'all';
let signupMode = false;
let session = JSON.parse(localStorage.getItem('nexus-session') || 'null');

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
    const baseHeaders = { 'Content-Type': 'application/json' };

    if (session) {
        baseHeaders.Authorization = `Bearer ${session.token}`;
    }

    return baseHeaders;
}

async function load() {
    const response = await fetch('/api/products');
    products = await response.json();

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
        accountButton.innerHTML = `Hello, ${session.user_id}<br><b>My Account · Sign out</b>`;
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
                                src="${product.image_url}?auto=format&fit=crop&w=500&q=80"
                                alt="${product.product_name}"
                            >
                        </div>
                        <span class="tag">${discount}% OFF</span>
                        <h3>${product.product_name}</h3>
                        <span class="brand-name">${product.brand}</span>
                        <span class="rating">★ ${product.rating} (${product.total_reviews})</span>
                        <div class="price">
                            ${money(product.discount_price)}
                            <del>${money(product.price)}</del>
                        </div>
                        <button class="add" onclick="add('${product.product_id}')">+</button>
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
                            src="${item.image_url}?auto=format&fit=crop&w=150&q=70"
                            alt="${item.product_name}"
                        >
                        <div>
                            <b>${item.product_name}</b>
                            <small>${item.qty} × ${money(item.discount_price)}</small>
                            <button onclick="removeItem('${item.product_id}')">Remove</button>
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

    const response = await fetch('/api/checkout', {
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

    document.querySelector('#authTitle').textContent = signupMode
        ? 'Create your account'
        : 'Sign in';
    document.querySelector('#authHint').textContent = signupMode
        ? 'Your Nexus ID will be used to sign in.'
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
    const response = await fetch(`/api/auth/${mode}`, {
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
    localStorage.setItem('nexus-session', JSON.stringify(data));
    closeAuth();
    renderSession();
}

function logout() {
    localStorage.removeItem('nexus-session');
    session = null;
    renderSession();
}

async function createAdmin(event) {
    event.preventDefault();

    const response = await fetch('/api/admin/create', {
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
            fetch(endpoint, { headers: headers() }).then((response) => response.json())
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
                        <b>${order.order_id}</b>
                        <small>${order.user_id} · ${order.updated_at}</small>
                        <select onchange="setOrderStatus('${order.order_id}', this.value)">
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
                            <b>${item.filename}</b>
                            <small>${preview}</small>
                        </div>
                        <button
                            class="knowledge-delete"
                            onclick="deleteKnowledge('${item.filename}')"
                            aria-label="Delete ${item.filename}"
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
                        <b>${log.role} · ${log.user_id}</b>
                        <small>${log.created_at}</small>
                        <br>Q: ${log.query}
                        <br>A: ${log.reply}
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

    const authHeaders = session
        ? { Authorization: `Bearer ${session.token}` }
        : {};

    const response = await fetch('/api/admin/knowledge/upload', {
        method: 'POST',
        headers: authHeaders,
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
    const response = await fetch(`/api/admin/monitoring/${id}`, {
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

    const response = await fetch('/api/admin/knowledge', {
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

    const response = await fetch(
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
        chat.innerHTML += `
            <p class="bot">
                Please sign in first so I can securely access your orders and personalised tools.
            </p>
        `;
        chat.scrollTop = chat.scrollHeight;
        openAuth();
        return;
    }

    chat.innerHTML += `<p class="user">${message}</p>`;
    input.value = '';

    try {
        const response = await fetch('/api/assistant', {
            method: 'POST',
            headers: headers(),
            body: JSON.stringify({ message })
        });

        const data = await response.json();
        const reply = response.ok
            ? data.reply
            : data.detail || 'I could not process that request.';

        chat.innerHTML += `<p class="bot">${reply}</p>`;
    } catch {
        chat.innerHTML += `
            <p class="bot">
                I cannot reach the Nexus assistant right now. Please try again.
            </p>
        `;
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
        const response = await fetch('/api/notifications', {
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
            await fetch('/api/notifications/read', {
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

load();
