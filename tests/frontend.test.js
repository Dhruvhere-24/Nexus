const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('static/app.js','utf8');
const element = {addEventListener() {}};
const {JSDOM} = require('jsdom');
const page = {
    URL,
    DOMPurify: require('../static/vendor/purify.min.js')(new JSDOM('').window),
    setInterval() {},
    markdownit: require('../static/vendor/markdown-it.min.js'),
    document: {
        querySelectorAll: () => [],
        querySelector: () => element,
        createElement: () => ({}),
        addEventListener() {}
    },
    localStorage: {getItem() {}, removeItem() {}}
};
vm.runInNewContext(source.replace(/\nload\(\);\s*$/, ''), page);

test('chat renders literal text', () => {
    let child;
    const text = '<b>customer text</b>';
    page.appendChat({appendChild(value) {child = value;}}, 'user', text);
    assert.equal(child.textContent, text);
    assert.equal(child.innerHTML, undefined);
});

test('admin logs and knowledge previews escape markup', () => {
    const text = '<b>customer text</b>';
    page.renderAgentLogs([{query:text, reply:text}]);
    assert.ok(element.innerHTML.includes('&lt;b&gt;customer text&lt;/b&gt;'));
    assert.ok(!element.innerHTML.includes(text));
    page.renderKnowledge([{filename:'file.txt',content:text}]);
    assert.ok(!element.innerHTML.includes(text));
});

test('API sends the required header and no bearer token', async () => {
    page.fetch = async (url, options) => options;
    const {headers} = await page.api('/api/auth/logout', {method:'POST'});
    assert.equal(headers['X-Nexus'], '1');
    assert.equal(headers.Authorization, undefined);
});

function botReply(message) {
    let bubble;
    page.appendChat({appendChild(node) {bubble = node;}}, 'bot', message);
    return bubble.innerHTML;
}

test('assistant formats emphasis, headings and product lists', () => {
    const html = botReply('## Electronics\n\nWhich **category** or **type of product**?\n\n* Mobile phones\n* Laptops\n* Audio equipment');
    assert.match(html, /<h2>Electronics<\/h2>/);
    assert.match(html, /<strong>category<\/strong>/);
    assert.equal(html.match(/<li>/g).length, 3);
    assert.match(botReply('one\ntwo'), /<br>/);
    assert.match(botReply('1. First\n2. Next'), /<ol>/);
    assert.match(botReply('    sample code'), /<pre><code>/);
    assert.match(botReply('| Item | Price |\n| --- | --- |\n| Phone | 100 |'), /<table>/);
});

test('assistant escapes HTML, blocks unsafe links and avoids remote images', () => {
    const html = botReply('<b>plain</b> [bad](javascript:void) ![image](https://example.org/photo)');
    assert.match(html, /&lt;b&gt;plain/);
    assert.doesNotMatch(html, /<b>|<img|href="javascript:/i);
    assert.match(botReply('[Details](https://example.org)'), /rel="noopener noreferrer"/);
});

test('cart addition persists only known products within available stock', () => {
    let saved;
    page.localStorage.setItem = (key, value) => {saved = JSON.parse(value);};
    vm.runInNewContext("products = [{product_id:'P001', discount_price:25}]; cart = [];", page);
    assert.equal(page.applyCartAddition({product_id:'unknown',stock:1}), false);
    assert.equal(page.applyCartAddition({product_id:'P001',stock:1}), true);
    assert.equal(saved[0].qty, 1);
    assert.equal(page.applyCartAddition({product_id:'P001',stock:1}), false);
    assert.equal(page.applyCartAddition({product_id:'P001',stock:2}), true);
    assert.equal(saved[0].qty, 2);
});

test('product image origin is restricted', () => {
    for (const value of ['data:text/html,x','javascript:alert(1)','https://images.unsplash.com.other.org/a'])
        assert.equal(page.imageUrl(value), '/static/missing.svg');
    assert.equal(page.imageUrl('https://images.unsplash.com/photo-1'), 'https://images.unsplash.com/photo-1');
});

test('service errors do not display exception details', async () => {
    page.fetch = async () => {throw Error('private');};
    const response = await page.api('/api/products');
    assert.equal(response.status, 503);
    assert.doesNotMatch((await response.json()).detail, /private/);
});

test('storefront controls work without inline scripts', () => {
    const window = new JSDOM(fs.readFileSync('static/index.html','utf8'), {
        url:'https://example.org/', runScripts:'outside-only'
    }).window;
    assert.doesNotMatch(window.document.body.innerHTML, /\son\w+=/i);
    window.eval(source.replace(/\nload\(\);\s*$/, '') + '\nrenderSession(); renderCategories();');
    window.document.querySelector('[data-click="toggleCart"]').click();
    assert.ok(window.document.querySelector('#cart').classList.contains('open'));
    window.close();
});

test('admin can search and review refunds without rendering customer HTML', async () => {
    const window = new JSDOM(fs.readFileSync('static/index.html','utf8'), {
        url:'https://example.org/', runScripts:'outside-only'
    }).window;
    try {
        window.eval(source.replace(/\nload\(\);\s*$/, '') + `
            tickets = [{id:7, user_id:'tester', refund_order:'ORD123', product_names:'Phone',
                message:'<img src=x onerror=alert(1)>', status:'open', total:45}];
            filterTickets();
        `);
        const rows = window.document.querySelector('#ticketRows');
        const search = window.document.querySelector('#ticketSearch');
        assert.equal(rows.querySelector('img'), null);
        assert.match(rows.textContent, /ORD123.*tester.*Phone/);
        search.value = 'missing';
        search.dispatchEvent(new window.Event('input'));
        assert.equal(rows.querySelectorAll('button').length, 0);
        search.value = 'phone';
        search.dispatchEvent(new window.Event('input'));
        assert.equal(rows.querySelectorAll('button').length, 2);
        window.confirm = () => true;
        let request;
        window.fetch = async (url, options) => {
            request = [url, JSON.parse(options.body).status];
            return {ok:true, json:async () => ({synced:true})};
        };
        rows.querySelector('button').click();
        await new Promise(resolve => setImmediate(resolve));
        assert.deepEqual(request, ['/api/admin/escalations/7','approved']);
        assert.match(window.document.querySelector('#ticketNotice').textContent, /notified/);
    } finally {
        window.close();
    }
});

test('display newest matching logs with 5, 10 and all limits', () => {
    const window = new JSDOM(fs.readFileSync('static/index.html','utf8'), {
        url:'https://example.org/', runScripts:'outside-only'
    }).window;
    try {
        window.eval(source.replace(/\nload\(\);\s*$/, '') + 'logsCache = Array.from({length:12},(_,i)=>({user_id:"user"+i, role:i<6?"admin":"user", query:"Question "+i, reply:"Answer"})); filterLogs();');
        const limit = window.document.querySelector('#logLimit');
        const count = () => window.document.querySelectorAll('#agentLogs details').length;
        assert.equal(count(),5);
        for (const [value, expected] of [['10',10],['all',12],['5',5]]) {
            limit.value = value;
            limit.dispatchEvent(new window.Event('change'));
            assert.equal(count(), expected);
        }
        const search = window.document.querySelector('#logSearch');
        search.value = 'user11';
        search.dispatchEvent(new window.Event('input'));
        assert.equal(count(),1);
        assert.match(window.document.querySelector('#agentLogs').textContent,/Question 11/);
    } finally {
        window.close();
    }
});
