from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import threading
import time
import requests
import os

app = Flask(__name__)
CORS(app)

# Data store
connected_colabs = {}
bot_assignments = {}
bot_counter = 0

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html>
<head>
    <title>ZOOM BOT CONTROLLER</title>
    <style>
        body { font-family: Arial; background: #0f172a; color: white; padding: 20px; }
        .container { max-width: 600px; margin: auto; }
        .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 20px; border-radius: 10px; text-align: center; }
        .stats { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin: 20px 0; }
        .stat-card { background: #1e293b; padding: 20px; border-radius: 10px; text-align: center; }
        .stat-value { font-size: 2.5em; color: #667eea; }
        .control-panel { background: #1e293b; padding: 20px; border-radius: 10px; }
        input, button { width: 100%; padding: 10px; margin: 5px 0; border-radius: 5px; }
        button { background: #667eea; color: white; border: none; cursor: pointer; }
        .colab-list { margin-top: 20px; }
        .colab-item { background: #334155; padding: 10px; margin: 5px 0; border-radius: 5px; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🤖 ZOOM BOT CONTROLLER</h1>
            <p>Connected Colabs: <span id="totalColabs">0</span></p>
        </div>
        
        <div class="stats">
            <div class="stat-card">
                <div class="stat-value" id="availableSlots">0</div>
                <div>Available Slots</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="totalBots">0</div>
                <div>Active Bots</div>
            </div>
        </div>
        
        <div class="control-panel">
            <h2>🚀 Launch Bots</h2>
            <input type="text" id="meetingId" placeholder="Meeting ID">
            <input type="text" id="passcode" placeholder="Passcode (optional)">
            <input type="number" id="botCount" placeholder="Number of Bots" value="10">
            <input type="number" id="duration" placeholder="Duration (minutes)" value="60">
            <button onclick="launchBots()">LAUNCH BOTS</button>
            <button onclick="terminateAll()" style="background: #dc2626;">TERMINATE ALL</button>
        </div>
        
        <div class="colab-list">
            <h3>📡 Connected Colabs</h3>
            <div id="colabContainer"></div>
        </div>
    </div>
    
    <script>
        async function fetchStats() {
            const res = await fetch('/stats');
            const data = await res.json();
            
            document.getElementById('totalColabs').textContent = data.total_colabs;
            document.getElementById('totalBots').textContent = data.total_bots;
            
            let available = 0;
            for(let id in data.colabs) {
                available += (10 - (data.colabs[id].busy_workers || 0));
            }
            document.getElementById('availableSlots').textContent = available;
            
            let html = '';
            for(let id in data.colabs) {
                html += `<div class="colab-item">Colab: ${id.substring(0,8)}... | Bots: ${data.colabs[id].busy_workers || 0}/10</div>`;
            }
            document.getElementById('colabContainer').innerHTML = html || 'No colabs connected';
        }
        
        async function launchBots() {
            const res = await fetch('/launch', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    meeting_id: document.getElementById('meetingId').value,
                    passcode: document.getElementById('passcode').value,
                    bot_count: document.getElementById('botCount').value,
                    duration: document.getElementById('duration').value
                })
            });
            alert('Bots launching...');
        }
        
        async function terminateAll() {
            if(confirm('Terminate all bots?')) {
                await fetch('/terminate_all', {method: 'POST'});
                alert('Terminating...');
            }
        }
        
        setInterval(fetchStats, 2000);
        fetchStats();
    </script>
</body>
</html>
'''

@app.route('/')
def home():
    return render_template_string(HTML_TEMPLATE)

@app.route('/stats')
def stats():
    return jsonify({
        'colabs': connected_colabs,
        'total_colabs': len(connected_colabs),
        'total_bots': sum(1 for tasks in bot_assignments.values() for t in tasks)
    })

@app.route('/register', methods=['POST'])
def register():
    data = request.json
    colab_id = data['colab_id']
    connected_colabs[colab_id] = {
        'busy_workers': 0,
        'last_seen': time.time()
    }
    bot_assignments[colab_id] = []
    return jsonify({'status': 'ok'})

@app.route('/heartbeat', methods=['POST'])
def heartbeat():
    data = request.json
    colab_id = data['colab_id']
    if colab_id in connected_colabs:
        connected_colabs[colab_id]['last_seen'] = time.time()
    return jsonify({'status': 'ok'})

@app.route('/get_tasks/<colab_id>')
def get_tasks(colab_id):
    tasks = bot_assignments.get(colab_id, [])
    bot_assignments[colab_id] = []
    return jsonify({'tasks': tasks})

@app.route('/launch', methods=['POST'])
def launch():
    global bot_counter
    data = request.json
    meeting_id = data['meeting_id']
    passcode = data.get('passcode', '')
    bot_count = int(data['bot_count'])
    duration = int(data.get('duration', 60))
    
    available = [cid for cid, colab in connected_colabs.items() 
                if colab['busy_workers'] < 10]
    
    if not available:
        return jsonify({'error': 'No colabs available'}), 400
    
    per_colab = bot_count // len(available)
    remainder = bot_count % len(available)
    
    for i, colab_id in enumerate(available):
        count = per_colab + (1 if i < remainder else 0)
        for j in range(count):
            bot_counter += 1
            bot_id = f"bot_{bot_counter}"
            bot_assignments[colab_id].append({
                'bot_id': bot_id,
                'meeting_id': meeting_id,
                'passcode': passcode,
                'duration': duration
            })
            connected_colabs[colab_id]['busy_workers'] += 1
    
    return jsonify({'status': 'launched'})

@app.route('/task_complete', methods=['POST'])
def task_complete():
    data = request.json
    colab_id = data['colab_id']
    if colab_id in connected_colabs:
        connected_colabs[colab_id]['busy_workers'] -= 1
    return jsonify({'status': 'ok'})

@app.route('/terminate_all', methods=['POST'])
def terminate_all():
    for colab_id in bot_assignments:
        bot_assignments[colab_id] = []
    for colab_id in connected_colabs:
        connected_colabs[colab_id]['busy_workers'] = 0
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)