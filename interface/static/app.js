const ADMIN_PASS = "hri2026"; // Hardcoded for local study

let scenarios = [
    'Immediate (No Clarification)', 
    'Audio Only', 
    'Gesture Only', 
    'Hybrid (Audio + Gesture)'
];

let currentTrialIndex = 0;
let sessionData = {
    user: {
        uuid: null,
        studyType: null
    },
    trials: []
};

let trialStartTime = null;
let currentTrialData = {};
let robotTelemetry = null;

function showScreen(screenId) {
    document.querySelectorAll('.screen').forEach(s => s.classList.add('hidden'));
    const target = document.getElementById(`screen-${screenId}`);
    if (target) {
        target.classList.remove('hidden');
    }
    
    // Show floating admin button only if user is in-study
    const adminFloat = document.getElementById('admin-float-btn');
    if (adminFloat) {
        if (screenId !== 'admin-login' && screenId !== 'admin-dashboard') {
            adminFloat.classList.remove('hidden');
        } else {
            adminFloat.classList.add('hidden');
        }
    }
}

// --- ROBOT TELEMETRY & STATUS POLLING ---
async function fetchRobotStatus() {
    try {
        const res = await fetch('/api/robot/status');
        if (res.ok) {
            const data = await res.json();
            robotTelemetry = data;
            updateRobotUI(data);
        } else {
            updateRobotUI({ status: 'offline', backend: 'NONE' });
        }
    } catch (e) {
        updateRobotUI({ status: 'offline', backend: 'NONE' });
    }
}

function updateRobotUI(data) {
    // Admin Dashboard Pill
    const adminPill = document.getElementById('admin-robot-status-pill');
    if (adminPill) {
        if (data.status === 'online') {
            if (data.backend === 'REMOTE_STRETCH') {
                adminPill.className = "px-4 py-2 rounded-full text-xs font-mono font-bold bg-green-100 text-green-800 border border-green-300";
                adminPill.innerHTML = `🟢 Stretch 2 Hardware Online (${data.robot?.mode || 'REAL'})`;
            } else {
                adminPill.className = "px-4 py-2 rounded-full text-xs font-mono font-bold bg-blue-100 text-blue-800 border border-blue-300";
                adminPill.innerHTML = `🟡 Local Stretch Controller (Mock Ready)`;
            }
        } else {
            adminPill.className = "px-4 py-2 rounded-full text-xs font-mono font-bold bg-red-100 text-red-800 border border-red-300";
            adminPill.innerHTML = `🔴 Stretch 2 Offline`;
        }
    }

    // Telemetry readout
    const readout = document.getElementById('admin-telemetry-readout');
    if (readout && data.robot) {
        const v = data.robot.battery_voltage || '--';
        const lid = data.lidar?.forward_clearance_m || '--';
        readout.innerText = `Battery: ${v}V | Lidar Clear: ${lid}m`;
    }

    // Trial Screen HUD
    const hud = document.getElementById('trial-hud-badge');
    if (hud) {
        if (data.status === 'online') {
            hud.className = "text-xs bg-green-50 text-green-700 px-3 py-1.5 rounded-full font-mono border border-green-200";
            hud.innerText = data.backend === 'REMOTE_STRETCH' ? "🟢 Stretch 2 Connected" : "🟢 Stretch System Ready";
        } else {
            hud.className = "text-xs bg-yellow-50 text-yellow-700 px-3 py-1.5 rounded-full font-mono border border-yellow-200";
            hud.innerText = "🟡 Standby Mode";
        }
    }
}

// Poll every 3 seconds
setInterval(fetchRobotStatus, 3000);
fetchRobotStatus();

// --- HARDWARE DIAGNOSTICS & ADMIN TOOLS ---
async function saveRobotConfig() {
    const url = document.getElementById('admin-robot-url').value.trim();
    if (!url) return;
    try {
        await fetch('/api/robot/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ robot_url: url })
        });
        alert(`Updated Robot Server Endpoint to: ${url}`);
        fetchRobotStatus();
    } catch (e) {
        alert("Failed to save config: " + e);
    }
}

async function checkRobotConnection() {
    await fetchRobotStatus();
    if (robotTelemetry && robotTelemetry.status === 'online') {
        alert(`Success! Robot Backend: ${robotTelemetry.backend}\nMode: ${robotTelemetry.robot?.mode}\nBattery: ${robotTelemetry.robot?.battery_voltage}V`);
    } else {
        alert("Robot is currently unreachable. Make sure the robot server is running on the Stretch 2 (python physical_robot/robot_server.py).");
    }
}

async function testRobotSpeaker() {
    const phrase = prompt("Enter text to speak on robot speaker:", "Hello! Testing Stretch 2 on-board audio speaker. One, two, three.");
    if (!phrase) return;
    try {
        const res = await fetch('/api/robot/test_tts', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: phrase })
        });
        const d = await res.json();
        alert(`Speaker triggered: "${phrase}"`);
    } catch (e) {
        alert("TTS trigger error: " + e);
    }
}

async function testClarificationGesture() {
    try {
        await fetch('/api/robot/test_gesture', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ type: 'inquiry_sweep' })
        });
        alert("Inquiry Gesture triggered on robot! Robot is extending arm and sweeping between options.");
    } catch (e) {
        alert("Gesture trigger error: " + e);
    }
}

async function testConfirmNod() {
    try {
        await fetch('/api/robot/test_gesture', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ type: 'nod' })
        });
        alert("Confirm Nod gesture triggered!");
    } catch (e) {
        alert("Nod error: " + e);
    }
}

async function alignCameraToHand() {
    try {
        await fetch('/api/robot/align_camera', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: 'workspace' })
        });
        appendLogMessage("Vision Gaze", "Camera optical axis pivoted to align directly with hand and tabletop workspace.", "gesture");
    } catch (e) {
        alert("Camera alignment error: " + e);
    }
}

async function stowRobotArm() {
    try {
        await fetch('/api/robot/stow', { method: 'POST' });
        alert("Robot arm stowed in safe transit pose.");
    } catch (e) {
        alert("Stow error: " + e);
    }
}

// --- ADMIN DASHBOARD & SETUP LOGIC ---
function loginAdmin() {
    if (document.getElementById('admin-pass').value === ADMIN_PASS) {
        showScreen('admin-dashboard');
        fetchRobotStatus();
    } else {
        alert("Incorrect Password");
    }
}

function generateUUID() {
    return 'user_' + Math.random().toString(36).substr(2, 6);
}

function setupNewUser() {
    const type = document.getElementById('admin-study-type').value;
    sessionData.user.uuid = generateUUID();
    sessionData.user.studyType = type;
    alert(`New Participant Ready!\n\nWrite down this UUID for long-term tracking: ${sessionData.user.uuid}\n\nPlease hand the device to the user.`);
    showScreen('onboarding');
}

function setupTestUser() {
    const type = document.getElementById('admin-study-type').value;
    sessionData.user.uuid = "test_user";
    sessionData.user.studyType = type;
    showScreen('onboarding');
}

function resumeUser() {
    const uuid = document.getElementById('admin-resume-uuid').value.trim();
    if (!uuid) { alert("Enter a valid UUID"); return; }
    sessionData.user.uuid = uuid;
    sessionData.user.studyType = "within"; // Default for resumed
    alert(`Resuming Participant: ${uuid}\n\nPlease hand the device to the user.`);
    showScreen('onboarding');
}

function openAdminModal() { 
    document.getElementById('admin-modal').classList.remove('hidden'); 
    document.getElementById('modal-user-uuid').innerText = sessionData.user.uuid || 'None';
    document.getElementById('modal-trial-cond').innerText = currentTrialData.scenario || 'None';
}

function closeAdminModal() { 
    document.getElementById('admin-modal').classList.add('hidden');
    document.getElementById('admin-modal-actions').classList.add('hidden');
    document.getElementById('modal-unlock-btn').classList.remove('hidden');
    document.getElementById('modal-admin-pass').value = '';
}

function unlockAdminModal() {
    if (document.getElementById('modal-admin-pass').value === ADMIN_PASS) {
        document.getElementById('admin-modal-actions').classList.remove('hidden');
        document.getElementById('modal-unlock-btn').classList.add('hidden');
    } else {
        alert("Incorrect Password");
    }
}

function pauseStudy() {
    alert("Study Paused. The screen is locked until the admin clicks OK.");
}

function restartStudy() {
    if (confirm("Are you sure you want to restart this participant's session? All unsaved current progress will be lost.")) {
        closeAdminModal();
        currentTrialIndex = 0;
        showScreen('onboarding');
    }
}

async function deleteParticipant() {
    if (confirm("WARNING: This will permanently delete ALL data for this UUID from the database. Proceed?")) {
        try {
            await fetch('/api/delete_user', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ uuid: sessionData.user.uuid })
            });
            alert("Participant Data Deleted.");
            closeAdminModal();
            window.location.reload();
        } catch (e) {
            console.error(e);
            alert("Failed to delete.");
        }
    }
}

// --- SPEECH RECOGNITION (STT) LOGIC ---
let recognition = null;
let isRecording = false;

if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    recognition = new SpeechRecognition();
    recognition.continuous = false;
    recognition.interimResults = true;

    recognition.onstart = function() {
        isRecording = true;
        const micBtn = document.getElementById('mic-btn');
        if (micBtn) {
            micBtn.classList.remove('bg-red-500', 'hover:bg-red-600');
            micBtn.classList.add('bg-green-500', 'hover:bg-green-600', 'animate-pulse');
            document.getElementById('mic-text').innerText = 'Listening...';
        }
    };

    recognition.onresult = function(event) {
        let transcript = '';
        for (let i = event.resultIndex; i < event.results.length; ++i) {
            transcript += event.results[i][0].transcript;
        }
        
        const tutorialScreen = document.getElementById('screen-tutorial');
        if (tutorialScreen && !tutorialScreen.classList.contains('hidden')) {
            const transcriptSpan = document.getElementById('tutorial-transcript');
            if (transcriptSpan) {
                transcriptSpan.innerText = transcript;
                transcriptSpan.classList.remove('text-gray-500', 'italic');
                transcriptSpan.classList.add('text-black');
            }
        } else {
            const cmdInput = document.getElementById('command-input');
            if (cmdInput) cmdInput.value = transcript;
        }
    };

    recognition.onerror = function(event) {
        console.error("Speech Recognition Error: ", event.error);
        stopRecordingUI();
    };

    recognition.onend = function() {
        stopRecordingUI();
    };
} else {
    console.warn("Web Speech API not supported in this browser.");
}

function stopRecordingUI() {
    isRecording = false;
    const micBtn = document.getElementById('mic-btn');
    if (micBtn) {
        micBtn.classList.remove('bg-green-500', 'hover:bg-green-600', 'animate-pulse');
        micBtn.classList.add('bg-red-500', 'hover:bg-red-600');
        document.getElementById('mic-text').innerText = 'Speak';
    }
}

function toggleSpeechRecognition() {
    if (!recognition) {
        alert("Speech Recognition is not supported in this browser. Please use Chrome or Edge.");
        return;
    }
    if (isRecording) {
        recognition.stop();
    } else {
        const cmdInput = document.getElementById('command-input');
        if (cmdInput) cmdInput.value = '';
        recognition.start();
    }
}

// --- TUTORIAL LOGIC ---
function startTutorial() {
    const age = document.getElementById('user-age').value;
    if (!age) { alert("Please enter your age."); return; }
    sessionData.user.age = age;
    showScreen('tutorial');
}

let testMediaRecorder;
let testAudioChunks = [];

async function recordTestAudio() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        testMediaRecorder = new MediaRecorder(stream);
        const btn = document.getElementById('tutorial-record-btn');
        const player = document.getElementById('tutorial-audio-player');
        
        testMediaRecorder.ondataavailable = e => { testAudioChunks.push(e.data); };
        
        testMediaRecorder.onstop = () => {
            const audioBlob = new Blob(testAudioChunks, { type: 'audio/webm' });
            const audioUrl = URL.createObjectURL(audioBlob);
            player.src = audioUrl;
            player.classList.remove('hidden');
            btn.innerText = "🔴 Record Test Audio (3s)";
            btn.classList.remove('bg-green-500');
            btn.classList.add('bg-red-500');
            testAudioChunks = [];
        };

        testMediaRecorder.start();
        btn.innerText = "Listening...";
        btn.classList.remove('bg-red-500');
        btn.classList.add('bg-green-500');
        
        if (recognition) {
            const transcriptSpan = document.getElementById('tutorial-transcript');
            if (transcriptSpan) {
                transcriptSpan.innerText = "Listening...";
                transcriptSpan.classList.add('italic', 'text-gray-500');
                transcriptSpan.classList.remove('text-black');
            }
            recognition.start();
        }
        
        setTimeout(() => {
            if (testMediaRecorder && testMediaRecorder.state === "recording") testMediaRecorder.stop();
            if (recognition) {
                try { recognition.stop(); } catch(e) {}
            }
        }, 3000);
        
    } catch (err) {
        alert("Microphone access denied or unavailable.");
        console.error(err);
    }
}

function finishTutorial() { 
    startTrials(); 
}

// --- TRIAL EXECUTION & CONDITION MAPPING ---
function startTrials() {
    if (sessionData.user.studyType === 'between-immediate') {
        scenarios = ['Immediate (No Clarification)'];
    } else if (sessionData.user.studyType === 'between-audio') {
        scenarios = ['Audio Only'];
    } else if (sessionData.user.studyType === 'between-gesture') {
        scenarios = ['Gesture Only'];
    } else if (sessionData.user.studyType === 'between-hybrid') {
        scenarios = ['Hybrid (Audio + Gesture)'];
    }
    
    document.getElementById('trial-total').innerText = scenarios.length;
    currentTrialIndex = 0;
    loadTrial();
}

function loadTrial() {
    if (currentTrialIndex >= scenarios.length) {
        showScreen('debrief');
        return;
    }

    const scenario = scenarios[currentTrialIndex];
    document.getElementById('trial-counter').innerText = currentTrialIndex + 1;
    
    // Clear speech overlay & conversation log
    hideRobotSpeech();
    const logBox = document.getElementById('interaction-log-box');
    if (logBox) {
        logBox.innerHTML = `<div class="text-gray-400 italic">Trial ${currentTrialIndex + 1} started. Issue a command to the robot below.</div>`;
    }

    // Refresh live video stream source to ensure active connection
    const streamImg = document.getElementById('robot-live-stream');
    if (streamImg) {
        streamImg.src = "/api/robot/video_feed?t=" + Date.now();
    }

    currentTrialData = {
        scenario: scenario,
        interactionLogs: []
    };
    trialStartTime = Date.now();
    
    showScreen('trial');
}

// Map human readable scenario string to API condition parameter
function getApiCondition(scenario) {
    const s = scenario.toLowerCase();
    if (s.includes('immediate')) return 'immediate';
    if (s.includes('audio')) return 'audio';
    if (s.includes('gesture')) return 'gesture';
    if (s.includes('hybrid')) return 'hybrid';
    return 'hybrid';
}

async function sendCommand() {
    const inputField = document.getElementById('command-input');
    const commandText = inputField.value.trim();
    if (!commandText) return;

    // Log human command in UI
    appendLogMessage("You", commandText, "user");
    inputField.value = '';

    const sendBtn = document.getElementById('send-btn');
    const originalText = sendBtn.innerHTML;
    sendBtn.innerHTML = `<span>⏳ Processing...</span>`;
    sendBtn.disabled = true;

    const conditionParam = getApiCondition(currentTrialData.scenario);

    // Record in trial session
    currentTrialData.interactionLogs.push({
        sender: 'user',
        command: commandText,
        condition: conditionParam,
        timestamp: new Date().toISOString()
    });

    try {
        const response = await fetch('/api/robot/command', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                instruction: commandText,
                condition: conditionParam
            })
        });

        const result = await response.json();
        
        // Log robot response in trial data
        currentTrialData.interactionLogs.push({
            sender: 'robot',
            response: result,
            timestamp: new Date().toISOString()
        });

        // Handle Robot's Multimodal Response
        handleRobotResponse(result);

    } catch (err) {
        console.error("Robot command error:", err);
        appendLogMessage("System", "Could not reach robot server. Please check connection.", "error");
    } finally {
        sendBtn.innerHTML = originalText;
        sendBtn.disabled = false;
    }
}

function speakOnLaptop(text) {
    if ('speechSynthesis' in window && text) {
        try {
            window.speechSynthesis.cancel();
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 0.95;
            utterance.pitch = 1.0;
            window.speechSynthesis.speak(utterance);
        } catch (e) {
            console.warn("Laptop TTS playback failed:", e);
        }
    }
}

function handleRobotResponse(result) {
    if (result.robot_response) {
        appendLogMessage("🤖 Robot", result.robot_response, "robot");
        showRobotSpeech(result.robot_response, result.condition || "Clarification");

        // Laptop Speaker TTS: Speaks clearly through laptop speaker for Audio and Hybrid conditions
        const cond = (result.condition || currentTrialData.scenario || '').toLowerCase();
        if (cond.includes('audio') || cond.includes('hybrid')) {
            speakOnLaptop(result.robot_response);
        }
    }

    if (result.clarification_needed) {
        if (result.gesture_executed) {
            appendLogMessage("🦾 Gesture", "Robot performed an inquiry sweep pointing between objects on table.", "gesture");
        }
        document.getElementById('command-input').focus();
    } else if (result.status === "COMPLETED") {
        appendLogMessage("✅ Status", `Task executed: ${result.action || 'Target identified.'}`, "success");
    }
}

function appendLogMessage(sender, text, type) {
    const logBox = document.getElementById('interaction-log-box');
    if (!logBox) return;

    let styleClass = "bg-gray-100 text-gray-800";
    if (type === "user") styleClass = "bg-blue-50 text-blue-900 border-l-2 border-blue-500";
    if (type === "robot") styleClass = "bg-purple-50 text-purple-900 border-l-2 border-purple-500";
    if (type === "gesture") styleClass = "bg-yellow-50 text-yellow-900 italic";
    if (type === "success") styleClass = "bg-green-50 text-green-900 font-semibold";
    if (type === "error") styleClass = "bg-red-50 text-red-900";

    const msgDiv = document.createElement('div');
    msgDiv.className = `p-2 rounded ${styleClass}`;
    msgDiv.innerHTML = `<strong>${sender}:</strong> ${text}`;
    logBox.appendChild(msgDiv);
    logBox.scrollTop = logBox.scrollHeight;
}

function showRobotSpeech(text, mode) {
    const overlay = document.getElementById('robot-speech-overlay');
    const spokenEl = document.getElementById('robot-spoken-text');
    const badgeEl = document.getElementById('speech-mode-badge');
    if (overlay && spokenEl) {
        spokenEl.innerText = `"${text}"`;
        if (badgeEl) badgeEl.innerText = mode.toUpperCase();
        overlay.classList.remove('hidden');
    }
}

function hideRobotSpeech() {
    const overlay = document.getElementById('robot-speech-overlay');
    if (overlay) overlay.classList.add('hidden');
}

async function replayAction() {
    appendLogMessage("System", "Replaying last robot clarification gesture/speech...", "gesture");
    try {
        const res = await fetch('/api/robot/replay', { method: 'POST' });
        const result = await res.json();
        handleRobotResponse(result);
    } catch (e) {
        console.error("Replay error:", e);
    }
}

function endTrial(isSuccess) {
    const durationSec = (Date.now() - trialStartTime) / 1000.0;
    currentTrialData.success = isSuccess;
    currentTrialData.duration_seconds = durationSec;
    showScreen('evaluation');
}

async function submitEval(event) {
    event.preventDefault();
    const form = document.getElementById('eval-form');
    const formData = new FormData(form);
    
    const evalResults = {};
    formData.forEach((value, key) => { evalResults[key] = value; });
    
    currentTrialData.evaluation = evalResults;
    sessionData.trials.push(currentTrialData);
    
    // Save locally
    try {
        await fetch('/api/submit', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                user: sessionData.user,
                trial_index: currentTrialIndex,
                data: currentTrialData
            })
        });
    } catch (e) {
        console.error("Failed to save to backend:", e);
    }
    
    form.reset();
    currentTrialIndex++;
    loadTrial();
}
