let teamA = [];
let teamB = [];

async function searchHeroes(query, resultsId, side) {
    if (query.length < 2) {
        document.getElementById(resultsId).style.display = 'none';
        return;
    }
    const res = await fetch(`/api/search?q=${query}`);
    const heroes = await res.json();

    const dropdown = document.getElementById(resultsId);
    dropdown.innerHTML = '';
    dropdown.style.display = 'block';

    heroes.forEach(hero => {
        const div = document.createElement('div');
        div.className = 'result-item';
        div.textContent = hero.name;
        div.onclick = () => {
            addToTeam(hero, side);
            dropdown.style.display = 'none';
            document.getElementById(`${side}-search`).value = '';
        };
        dropdown.appendChild(div);
    });
}

function addToTeam(hero, side) {
    const team = side === 'teamA' ? teamA : teamB;
    if (team.find(h => h.id === hero.id)) return;

    team.push(hero);
    renderTeam(side);
}

function removeFromTeam(heroId, side) {
    if (side === 'teamA') {
        teamA = teamA.filter(h => h.id !== heroId);
    } else {
        teamB = teamB.filter(h => h.id !== heroId);
    }
    renderTeam(side);
}

function renderTeam(side) {
    const list = document.getElementById(`${side}-list`);
    const team = side === 'teamA' ? teamA : teamB;
    list.innerHTML = '';

    team.forEach(hero => {
        const div = document.createElement('div');
        div.className = 'team-member';
        div.innerHTML = `
            ${hero.name}
            <span class="remove-member" onclick="removeFromTeam(${hero.id}, '${side}')">X</span>
        `;
        list.appendChild(div);
    });
}

document.getElementById('teamA-search').oninput = (e) => searchHeroes(e.target.value, 'teamA-results', 'teamA');
document.getElementById('teamB-search').oninput = (e) => searchHeroes(e.target.value, 'teamB-results', 'teamB');

document.getElementById('start-team-battle').onclick = async () => {
    if (teamA.length === 0 || teamB.length === 0) {
        alert("Both teams must have at least one hero!");
        return;
    }

    const situation = document.getElementById('situation').value;
    const res = await fetch('/api/team-battle', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            team1: teamA.map(h => h.id),
            team2: teamB.map(h => h.id),
            situation: situation
        })
    });

    const data = await res.json();
    showResults(data);
};

function showResults(data) {
    const overlay = document.getElementById('battle-overlay');
    overlay.style.display = 'flex';

    document.getElementById('winner-name').textContent = data.winner_team;
    document.getElementById('victory-reason-text').textContent = data.victory_reason;

    const logContainer = document.getElementById('battle-log');
    logContainer.innerHTML = '';
    data.log.forEach(msg => {
        const p = document.createElement('p');
        p.textContent = msg;
        logContainer.appendChild(p);
    });
}
