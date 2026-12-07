(() => {
  const log = document.getElementById("community-chat-log");
  if (!log) return;

  const status = document.getElementById("community-connection-status");
  let lastId = Number(log.dataset.lastId || 0);

  function appendMessage(message) {
    const article = document.createElement("article");
    article.className = "community-message";
    article.dataset.messageId = String(message.id);

    const header = document.createElement("div");
    header.className = "community-message-header";
    const sender = document.createElement("strong");
    sender.textContent = message.nickname;
    const time = document.createElement("time");
    time.dateTime = message.sent_at;
    time.textContent = message.display_time;
    header.append(sender, time);
    article.append(header);

    if (message.body) {
      const body = document.createElement("p");
      body.textContent = message.body;
      article.append(body);
    }

    if (message.audio_url) {
      const audio = document.createElement("audio");
      audio.controls = true;
      audio.preload = "none";
      audio.src = message.audio_url;
      article.append(audio);
    }

    const empty = document.getElementById("community-chat-empty");
    if (empty) empty.remove();
    log.append(article);
    lastId = Math.max(lastId, Number(message.id));
  }

  async function pollMessages() {
    try {
      const url = new URL(log.dataset.pollUrl, window.location.origin);
      url.searchParams.set("after", String(lastId));
      const response = await fetch(url, {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!response.ok) throw new Error("La connexion au salon a été interrompue.");
      const data = await response.json();
      data.messages.forEach(appendMessage);
      status.textContent = "Connexion active. Les nouveaux messages arrivent automatiquement.";
    } catch (error) {
      status.textContent = error.message || "Impossible de récupérer les nouveaux messages.";
    } finally {
      window.setTimeout(pollMessages, 4000);
    }
  }

  window.setTimeout(pollMessages, 4000);

  const startButton = document.getElementById("community-record-start");
  const stopButton = document.getElementById("community-record-stop");
  const cancelButton = document.getElementById("community-record-cancel");
  const recordStatus = document.getElementById("community-record-status");
  const recordTimer = document.getElementById("community-record-timer");
  const audioInput = document.getElementById("id_voice_message");
  const preview = document.getElementById("community-audio-preview");
  const review = document.getElementById("community-audio-review");
  const removeAudioButton = document.getElementById("community-audio-remove");
  const messageForm = audioInput && audioInput.closest("form");
  const sendButton = messageForm && messageForm.querySelector('button[type="submit"]');
  const maxAudioBytes = 15 * 1024 * 1024;
  let audioPreviewUrl;

  if (!startButton || !stopButton || !cancelButton || !recordStatus || !recordTimer
    || !audioInput || !preview || !review || !removeAudioButton) return;

  function clearAudioPreview(clearInput) {
    if (audioPreviewUrl) {
      URL.revokeObjectURL(audioPreviewUrl);
      audioPreviewUrl = null;
    }
    preview.pause();
    preview.removeAttribute("src");
    preview.load();
    review.hidden = true;
    if (clearInput) audioInput.value = "";
  }

  function showAudioPreview(file) {
    if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
    audioPreviewUrl = URL.createObjectURL(file);
    preview.src = audioPreviewUrl;
    review.hidden = false;
  }

  function updateRecordTimer(startedAt) {
    const seconds = Math.floor((Date.now() - startedAt) / 1000);
    const minutes = Math.floor(seconds / 60);
    const remainingSeconds = seconds % 60;
    recordTimer.textContent = `${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`;
  }

  function stopMediaStream() {
    if (!mediaStream) return;
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }

  audioInput.addEventListener("change", () => {
    const file = audioInput.files && audioInput.files[0];
    if (!file) return;
    if (!file.size || file.size > maxAudioBytes) {
      clearAudioPreview(true);
      recordStatus.textContent = file.size
        ? "Ce fichier dépasse la limite de 15 Mo. Choisissez un audio plus court."
        : "Ce fichier audio est vide. Choisissez un autre enregistrement.";
      return;
    }
    clearAudioPreview(false);
    showAudioPreview(file);
    startButton.textContent = "Remplacer par un enregistrement";
    recordStatus.textContent = "Écoutez votre message, puis envoyez-le quand il est prêt.";
  });

  removeAudioButton.addEventListener("click", () => {
    clearAudioPreview(true);
    startButton.textContent = "Enregistrer une note vocale";
    recordStatus.textContent = "Audio supprimé. Vous pouvez enregistrer ou joindre un autre fichier.";
  });

  if (messageForm) {
    messageForm.addEventListener("submit", (event) => {
      if (preparingRecording || (recorder && recorder.state === "recording")) {
        event.preventDefault();
        recordStatus.textContent = "Terminez ou annulez l’enregistrement avant d’envoyer.";
        return;
      }
      if (sendButton) sendButton.disabled = true;
    });
  }

  window.addEventListener("pagehide", () => {
    window.clearInterval(recordingTimer);
    stopMediaStream();
    if (audioPreviewUrl) URL.revokeObjectURL(audioPreviewUrl);
  });

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder || !window.File || !window.DataTransfer) {
    startButton.disabled = true;
    recordStatus.textContent = "L’enregistrement direct n’est pas disponible dans ce navigateur. Vous pouvez joindre un audio depuis votre téléphone.";
    return;
  }

  if (window.isSecureContext === false) {
    startButton.disabled = true;
    recordStatus.textContent = "Le microphone nécessite une connexion HTTPS. Vous pouvez enregistrer avec votre téléphone puis joindre le fichier audio.";
    return;
  }

  let recorder;
  let mediaStream;
  let chunks = [];
  let recordedBytes = 0;
  let sizeLimitReached = false;
  let discardRecording = false;
  let preparingRecording = false;
  let recordingTimer;

  startButton.addEventListener("click", async () => {
    clearAudioPreview(true);
    startButton.disabled = true;
    audioInput.disabled = true;
    recordStatus.textContent = "Demande d’accès au microphone…";
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const formats = [
        "audio/webm;codecs=opus",
        "audio/ogg;codecs=opus",
        "audio/mp4",
        "audio/aac",
      ];
      const format = typeof MediaRecorder.isTypeSupported === "function"
        ? formats.find((type) => MediaRecorder.isTypeSupported(type))
        : null;
      recorder = format ? new MediaRecorder(mediaStream, { mimeType: format }) : new MediaRecorder(mediaStream);
      chunks = [];
      recordedBytes = 0;
      sizeLimitReached = false;
      discardRecording = false;
      recorder.addEventListener("dataavailable", (event) => {
        if (!event.data.size) return;
        chunks.push(event.data);
        recordedBytes += event.data.size;
        if (recordedBytes > maxAudioBytes && recorder.state === "recording") {
          sizeLimitReached = true;
          preparingRecording = true;
          recorder.stop();
          recordStatus.textContent = "Enregistrement arrêté : la limite de 15 Mo est atteinte.";
        }
      });
      recorder.addEventListener("stop", () => {
        window.clearInterval(recordingTimer);
        stopMediaStream();
        audioInput.disabled = false;
        startButton.hidden = false;
        startButton.disabled = false;
        stopButton.hidden = true;
        stopButton.disabled = false;
        cancelButton.hidden = true;
        cancelButton.disabled = false;
        recordTimer.hidden = true;
        preparingRecording = false;

        if (discardRecording) {
          chunks = [];
          discardRecording = false;
          startButton.textContent = "Enregistrer une note vocale";
          recordStatus.textContent = "Enregistrement annulé. Vous pouvez recommencer ou joindre un fichier.";
          return;
        }

        if (sizeLimitReached || recordedBytes > maxAudioBytes) {
          clearAudioPreview(true);
          startButton.textContent = "Enregistrer une note vocale";
          recordStatus.textContent = "La note dépasse 15 Mo et n’a pas été jointe. Recommencez avec un message plus court.";
          chunks = [];
          return;
        }

        try {
          const mimeType = recorder.mimeType || (chunks[0] && chunks[0].type) || "audio/webm";
          const blob = new Blob(chunks, { type: mimeType });
          if (!blob.size) {
            recordStatus.textContent = "Aucun son n’a été enregistré. Vérifiez le microphone et réessayez.";
            return;
          }
          const normalizedType = mimeType.toLowerCase();
          const extension = normalizedType.includes("ogg")
            ? "ogg"
            : normalizedType.includes("mp4")
              ? "m4a"
              : normalizedType.includes("aac")
                ? "aac"
                : normalizedType.includes("webm")
                  ? "webm"
                  : "";
          if (!extension) {
            recordStatus.textContent = "Ce format d’enregistrement n’est pas pris en charge. Joignez un fichier audio à la place.";
            return;
          }
          const file = new File([blob], `note-vocale.${extension}`, { type: mimeType });
          const transfer = new DataTransfer();
          transfer.items.add(file);
          audioInput.files = transfer.files;
          showAudioPreview(file);
          startButton.textContent = "Réenregistrer la note vocale";
          recordStatus.textContent = "Votre note vocale est prête. Écoutez-la avant de l’envoyer.";
        } catch (error) {
          clearAudioPreview(true);
          startButton.textContent = "Enregistrer une note vocale";
          recordStatus.textContent = "La note vocale n’a pas pu être préparée. Vous pouvez joindre un fichier audio.";
        }
        chunks = [];
      });
      recorder.start(1000);
      const startedAt = Date.now();
      startButton.hidden = true;
      stopButton.disabled = false;
      stopButton.hidden = false;
      cancelButton.disabled = false;
      cancelButton.hidden = false;
      recordTimer.hidden = false;
      updateRecordTimer(startedAt);
      recordingTimer = window.setInterval(() => updateRecordTimer(startedAt), 1000);
      recordStatus.textContent = "Enregistrement en cours. Terminez pour écouter votre message avant l’envoi.";
    } catch (error) {
      stopMediaStream();
      audioInput.disabled = false;
      startButton.disabled = false;
      recordStatus.textContent = "Microphone indisponible. Vérifiez l’autorisation du navigateur ou joignez un fichier audio.";
    }
  });

  stopButton.addEventListener("click", () => {
    if (!recorder || recorder.state !== "recording") return;
    preparingRecording = true;
    stopButton.disabled = true;
    cancelButton.hidden = true;
    recordStatus.textContent = "Préparation de votre note vocale…";
    recorder.stop();
  });

  cancelButton.addEventListener("click", () => {
    if (!recorder || recorder.state !== "recording") return;
    discardRecording = true;
    preparingRecording = true;
    cancelButton.disabled = true;
    stopButton.hidden = true;
    recordStatus.textContent = "Annulation de l’enregistrement…";
    recorder.stop();
  });
})();
