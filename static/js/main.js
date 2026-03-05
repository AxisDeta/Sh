let hero1Id = null;
let hero2Id = null;
let currentRecordId = null;
let lastBattleResult = null;
const heroSearchCache = new Map();
const imagePreloadCache = new Set();

function preloadImage(url) {
    if (!url || imagePreloadCache.has(url)) return;
    imagePreloadCache.add(url);
    const img = new Image();
    img.src = url;
}


function setPreviewImage(preview, imageUrl) {
    const img = preview ? preview.querySelector('img') : null;
    const hint = preview ? preview.querySelector('.image-loading-hint') : null;
    if (!img) return;

    img.classList.add('image-loading');
    if (hint) hint.style.display = 'block';

    const pre = new Image();
    pre.onload = () => {
        img.src = imageUrl;
        img.classList.remove('image-loading');
        if (hint) hint.style.display = 'none';
    };
    pre.onerror = () => {
        img.src = 'https://via.placeholder.com/250x350?text=IMAGE+UNAVAILABLE';
        img.classList.remove('image-loading');
        if (hint) hint.style.display = 'none';
    };
    pre.src = imageUrl;
}

function renderSearchResults(heroes, resultsDivId, previewId, heroNum) {
    const div = document.getElementById(resultsDivId);
    div.innerHTML = '';
    div.style.display = 'block';

    heroes.forEach(hero => {
        const item = document.createElement('div');
        item.className = 'result-item';
        item.innerHTML = `
            <img src="${hero.image_url}" loading="lazy" decoding="async" onerror="this.src='https://via.placeholder.com/40'"/>
            <div style="display:flex; flex-direction:column;">
                <span>${hero.name}</span>
                <small style="color:var(--accent); font-size:0.7rem;">${hero.tier}</small>
            </div>
        `;
        item.onclick = () => selectHero(hero, previewId, resultsDivId, heroNum);
        div.appendChild(item);

        // Warm image cache while dropdown is visible for near-instant preview swap.
        preloadImage(hero.image_url);
    });
}

async function searchHeroes(query, resultsDivId, previewId, heroNum) {
    if (query.length < 2) {
        document.getElementById(resultsDivId).style.display = 'none';
        return;
    }

    const normalized = query.trim().toLowerCase();
    if (heroSearchCache.has(normalized)) {
        renderSearchResults(heroSearchCache.get(normalized), resultsDivId, previewId, heroNum);
        return;
    }

    try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
        const heroes = await res.json();
        heroSearchCache.set(normalized, heroes);
        renderSearchResults(heroes, resultsDivId, previewId, heroNum);
    } catch (err) {
        console.error("Search failed:", err);
    }
}

function selectHero(hero, previewId, resultsDivId, heroNum) {
    console.log(`Selecting Hero ${heroNum}:`, hero.name);
    if (heroNum === 1) hero1Id = hero.id;
    else hero2Id = hero.id;

    const preview = document.getElementById(previewId);
    preloadImage(hero.image_url);
    setPreviewImage(preview, hero.image_url);
    preview.querySelector('.hero-name-display').innerText = hero.name;
    preview.classList.add('selected');

    const stats = preview.querySelectorAll('.stat-val');
    if (stats.length >= 6) {
        stats[0].innerText = hero.intelligence;
        stats[1].innerText = hero.strength;
        stats[2].innerText = hero.speed;
        stats[3].innerText = hero.durability;
        stats[4].innerText = hero.power;
        stats[5].innerText = hero.combat;
    }

    document.getElementById(resultsDivId).style.display = 'none';

    // Clear the search input
    const searchInput = document.getElementById(`hero${heroNum}-search`);
    if (searchInput) searchInput.value = '';
}

// Debounce function to limit API calls
function debounce(func, timeout = 150) {
    let timer;
    return (...args) => {
        clearTimeout(timer);
        timer = setTimeout(() => { func.apply(this, args); }, timeout);
    };
}

const debouncedSearch1 = debounce((val) => searchHeroes(val, 'hero1-results', 'hero1-preview', 1));
const debouncedSearch2 = debounce((val) => searchHeroes(val, 'hero2-results', 'hero2-preview', 2));

document.getElementById('hero1-search').oninput = (e) => debouncedSearch1(e.target.value);
document.getElementById('hero2-search').oninput = (e) => debouncedSearch2(e.target.value);

document.addEventListener('click', (e) => {
    if (!e.target.closest('.search-container')) {
        const results1 = document.getElementById('hero1-results');
        const results2 = document.getElementById('hero2-results');
        if (results1) results1.style.display = 'none';
        if (results2) results2.style.display = 'none';
    }
});

document.getElementById('start-battle').onclick = async () => {
    if (!hero1Id || !hero2Id) {
        alert("CRITICAL ERROR: Please selection BOTH fighters before engaging in combat!");
        return;
    }

    const situation = document.getElementById('situation').value;
    const prepTime = document.getElementById('prep-time-toggle').checked;
    const swap1 = document.getElementById('hero1-swap').checked;
    const swap2 = document.getElementById('hero2-swap').checked;
    const fightBtn = document.getElementById('start-battle');
    const originalBtnText = fightBtn ? fightBtn.textContent : 'Fight!';

    if (fightBtn) {
        fightBtn.disabled = true;
        fightBtn.classList.add('loading');
        fightBtn.textContent = 'Simulating...';
    }

    try {
        const res = await fetch('/api/battle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                hero1: hero1Id,
                hero2: hero2Id,
                situation,
                prep_time: prepTime,
                swap1,
                swap2
            })
        });

        if (!res.ok) {
            throw new Error(`Battle API failed with status ${res.status}`);
        }

        const result = await res.json();
        lastBattleResult = result;
        currentRecordId = result.record_id;
        showResults(result);
    } catch (err) {
        console.error("Battle simulation failed:", err);
        alert("Battle Engine Failure: Check terminal logs.");
    } finally {
        if (fightBtn) {
            fightBtn.disabled = false;
            fightBtn.classList.remove('loading');
            fightBtn.textContent = originalBtnText;
        }
    }
};

function showResults(result) {
    const overlay = document.getElementById('battle-overlay');
    overlay.style.display = 'flex';

    document.getElementById('winner-name').innerText = result.winner.name;
    const winnerImg = document.getElementById('winner-image');
    winnerImg.src = 'https://via.placeholder.com/250x350?text=Loading';
    const winnerPreload = new Image();
    winnerPreload.onload = () => { winnerImg.src = result.winner.image_url; };
    winnerPreload.onerror = () => { winnerImg.src = 'https://via.placeholder.com/250x350?text=IMAGE+UNAVAILABLE'; };
    winnerPreload.src = result.winner.image_url;

    // Fixed ID: victory-reason-text (used dash in index.html)
    const reasonContainer = document.getElementById('victory-reason-text');
    if (reasonContainer) {
        reasonContainer.innerText = result.victory_reason;
    }

    document.getElementById('hero1-final-score').innerText = result.score1;
    document.getElementById('hero2-final-score').innerText = result.score2;

    // Populate Feats
    const h1FeatsBox = document.getElementById('h1-feats-box');
    const h2FeatsBox = document.getElementById('h2-feats-box');
    if (h1FeatsBox) h1FeatsBox.innerHTML = `<strong>H1 FEATS:</strong> ${result.hero1_feats || 'No factual records found.'}`;
    if (h2FeatsBox) h2FeatsBox.innerHTML = `<strong>H2 FEATS:</strong> ${result.hero2_feats || 'No factual records found.'}`;

    // Reset votes display safely
    const agreeSpan = document.getElementById('count-agree');
    const disagreeSpan = document.getElementById('count-disagree');
    if (agreeSpan) agreeSpan.innerText = '0';
    if (disagreeSpan) disagreeSpan.innerText = '0';

    const logDiv = document.getElementById('battle-log');
    if (logDiv) {
        logDiv.innerHTML = '';
        result.log.forEach(entry => {
            const p = document.createElement('p');
            p.innerText = entry;
            logDiv.appendChild(p);
        });
    }
}

async function castVote(type) {
    if (!currentRecordId) return;
    try {
        const res = await fetch('/api/vote', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ record_id: currentRecordId, type })
        });
        const data = await res.json();
        document.getElementById('count-agree').innerText = data.agree;
        document.getElementById('count-disagree').innerText = data.disagree;
    } catch (err) {
        console.error("Voting failed:", err);
    }
}

const agreeBtn = document.getElementById('btn-agree');
const disagreeBtn = document.getElementById('btn-disagree');
if (agreeBtn) agreeBtn.onclick = () => castVote('agree');
if (disagreeBtn) disagreeBtn.onclick = () => castVote('disagree');

const exportBtn = document.getElementById('btn-export-card');
if (exportBtn) {
    exportBtn.onclick = () => {
        if (!lastBattleResult) {
            alert("TACTICAL ERROR: No battle data found. Please complete a simulation first!");
            return;
        }

        console.log("Exporting Combat Card for:", lastBattleResult.winner.name);

        const winner = document.getElementById('winner-name').innerText;
        const h1Score = document.getElementById('hero1-final-score').innerText;
        const h2Score = document.getElementById('hero2-final-score').innerText;
        const reason = document.getElementById('victory-reason-text').innerText;

        // Use the new names provided by the backend
        const h1Name = lastBattleResult.hero1_name || "Hero 1";
        const h2Name = lastBattleResult.hero2_name || "Hero 2";

        const cardHtml = `
            <html>
            <head>
                <title>COMBAT CARD: ${winner} WINS</title>
                <style>
                    body { background: #111; color: #ffde00; font-family: 'Courier New', Courier, monospace; text-align: center; padding: 50px; margin: 0; }
                    .card { border: 10px solid #ffde00; padding: 40px; background: #000; box-shadow: 20px 20px 0px #ffde00; display: inline-block; max-width: 600px; text-align: center; position: relative; margin-top: 20px; }
                    h1 { font-style: italic; font-size: 2.5rem; margin: 10px 0; border-bottom: 5px solid #ffde00; letter-spacing: 2px; }
                    .winner { color: #fff; font-size: 3.5rem; text-transform: uppercase; margin: 20px 0; font-weight: 900; filter: drop-shadow(0 0 10px #ffde00); }
                    .stats { font-size: 1.8rem; margin: 30px 0; display: flex; justify-content: space-around; font-weight: bold; border: 2px dashed #ffde00; padding: 20px; }
                    .reason { font-size: 1.1rem; line-height: 1.4; color: #ccc; border-left: 5px solid #ffde00; padding-left: 20px; text-align: left; margin-top: 20px; font-style: italic; }
                    .watermark { font-size: 0.7rem; color: #333; margin-top: 40px; text-transform: uppercase; letter-spacing: 5px; }
                    .export-tools { margin-bottom: 20px; text-align: center; }
                    .save-btn { background: #ffde00; color: #000; border: none; padding: 10px 30px; font-weight: 800; font-size: 1.2rem; cursor: pointer; border: 2px solid #000; margin-bottom: 20px; font-family: var(--comic-font); }
                    .save-btn:hover { background: #fff; }
                    @media print {
                        .save-btn { display: none; }
                        body { background: #fff; padding: 0; }
                        .card { box-shadow: none; border-color: #000; }
                    }
                </style>
            </head>
            <body>
                <div class="export-tools">
                    <button class="save-btn" onclick="window.print()">SAVE AS PDF / PRINT CARD</button>
                    <p style="color:#666; font-size:0.8rem;">(Tip: Use 'Save as PDF' in the destination menu to download)</p>
                </div>
                <div class="card">
                    <h1>OFFICIAL COMBAT CARD</h1>
                    <div class="winner">🏆 ${winner} 🏆</div>
                    <div class="stats">
                        <div style="color: #ffde00">${h1Name}: ${h1Score}</div>
                        <div style="color: #ff3e3e">${h2Name}: ${h2Score}</div>
                    </div>
                    <div class="reason">${reason}</div>
                    <div class="watermark">Verified by Superhero Battle Engine v2.0</div>
                </div>
            </body>
            </html>
        `;

        const win = window.open('', '_blank');
        if (win) {
            win.document.write(cardHtml);
            win.document.close();
        } else {
            // Fallback: Create a blob and open it
            const blob = new Blob([cardHtml], { type: 'text/html' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.target = '_blank';
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 100);
        }
    };
}

// Add global image error handling
document.addEventListener('error', function (e) {
    if (e.target.tagName.toLowerCase() === 'img') {
        console.log("Image failed to load, applying placeholder:", e.target.src);
        e.target.src = 'https://via.placeholder.com/250x350?text=IMAGE+CLASSIFIED';
    }
}, true);
