const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync('static/app.js','utf8');
const element = {addEventListener() {}};
const page = {
    markdownit: require('../static/vendor/markdown-it.min.js'),
    document: {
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
