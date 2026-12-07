document.addEventListener("DOMContentLoaded", () => {
  const messageButton = document.getElementById("contact-method-message");
  const voiceButton = document.getElementById("contact-method-voice");
  const messagePanel = document.getElementById("contact-message-panel");
  const voicePanel = document.getElementById("contact-voice-panel");
  const startButton = document.getElementById("contact-record-start");
  const stopButton = document.getElementById("contact-record-stop");
  const cancelButton = document.getElementById("contact-record-cancel");
  const status = document.getElementById("contact-record-status");
  const timer = document.getElementById("contact-record-timer");
  const audioInput = document.getElementById("id_voice_message");
  const preview = document.getElementById("contact-audio-preview");
  const review = document.getElementById("contact-audio-review");
  const removeButton = document.getElementById("contact-audio-remove");

  if (!messageButton || !voiceButton || !messagePanel || !voicePanel) return;

  function selectMethod(method) {
    const voice = method === "voice";
    messageButton.classList.toggle("is-active", !voice);
    voiceButton.classList.toggle("is-active", voice);
    messageButton.setAttribute("aria-checked", String(!voice));
    voiceButton.setAttribute("aria-checked", String(voice));
    messagePanel.hidden = voice;
    voicePanel.hidden = !voice;
  }

  messageButton.addEventListener("click", () => selectMethod("message"));
  voiceButton.addEventListener("click", () => selectMethod("voice"));

  if (!startButton || !stopButton || !cancelButton || !status || !timer || !audioInput || !preview || !review || !removeButton) return;

  const maxBytes = 15 * 1024 * 1024;
  let recorder;
  let stream;
  let chunks = [];
  let previewUrl;
  let recordingTimer;
  let discardRecording = false;

  function clearPreview(clearInput = true) {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
    preview.pause();
    preview.removeAttribute("src");
    preview.load();
    review.hidden = true;
    if (clearInput) audioInput.value = "";
  }

  function stopStream() {
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      stream = null;
    }
  }

  audioInput.addEventListener("change", () => {
    const file = audioInput.files && audioInput.files[0];
    if (!file) return;
    if (file.size > maxBytes) {
      clearPreview();
      status.textContent = "Ce fichier dépasse la limite de 15 Mo.";
      return;
    }
    clearPreview(false);
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    review.hidden = false;
    status.textContent = "Écoutez votre message vocal avant de l’envoyer.";
  });

  removeButton.addEventListener("click", () => {
    clearPreview();
    status.textContent = "Audio supprimé.";
  });

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
    startButton.disabled = true;
    status.textContent = "L’enregistrement direct n’est pas disponible. Vous pouvez joindre un fichier audio.";
  } else if (window.isSecureContext === false) {
    startButton.disabled = true;
    status.textContent = "Le microphone nécessite HTTPS. Vous pouvez joindre un fichier audio.";
  } else {
    startButton.addEventListener("click", async () => {
      clearPreview();
      startButton.disabled = true;
      status.textContent = "Demande d’accès au microphone…";
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const types = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/aac"];
        const type = types.find((item) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(item));
        recorder = type ? new MediaRecorder(stream, { mimeType: type }) : new MediaRecorder(stream);
        chunks = [];
        recorder.addEventListener("dataavailable", (event) => {
          if (event.data.size) chunks.push(event.data);
        });
        recorder.addEventListener("stop", () => {
          window.clearInterval(recordingTimer);
          stopStream();
          if (discardRecording) {
            discardRecording = false;
            chunks = [];
            startButton.disabled = false;
            startButton.hidden = false;
            stopButton.hidden = true;
            cancelButton.hidden = true;
            timer.hidden = true;
            status.textContent = "Enregistrement annulé.";
            return;
          }
          const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
          if (!blob.size || blob.size > maxBytes) {
            status.textContent = "La note n’a pas pu être ajoutée. Utilisez un message plus court.";
          } else {
            const extension = blob.type.includes("ogg") ? "ogg" : blob.type.includes("mp4") ? "m4a" : "webm";
            const file = new File([blob], `message-vocal.${extension}`, { type: blob.type });
            const transfer = new DataTransfer();
            transfer.items.add(file);
            audioInput.files = transfer.files;
            previewUrl = URL.createObjectURL(file);
            preview.src = previewUrl;
            review.hidden = false;
            status.textContent = "Écoutez votre message vocal avant de l’envoyer.";
          }
          startButton.disabled = false;
          startButton.hidden = false;
          stopButton.hidden = true;
          cancelButton.hidden = true;
          timer.hidden = true;
        });
        recorder.start();
        const startedAt = Date.now();
        recordingTimer = window.setInterval(() => {
          const seconds = Math.floor((Date.now() - startedAt) / 1000);
          timer.textContent = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
        }, 250);
        timer.hidden = false;
        startButton.hidden = true;
        stopButton.hidden = false;
        cancelButton.hidden = false;
        status.textContent = "Enregistrement en cours…";
      } catch (error) {
        startButton.disabled = false;
        status.textContent = "Accès au microphone refusé ou indisponible. Vous pouvez joindre un fichier audio.";
      }
    });
  }

  stopButton.addEventListener("click", () => {
    if (recorder && recorder.state === "recording") recorder.stop();
  });

  cancelButton.addEventListener("click", () => {
    if (recorder && recorder.state === "recording") {
      discardRecording = true;
      recorder.stop();
    }
    stopStream();
    window.clearInterval(recordingTimer);
    startButton.disabled = false;
    startButton.hidden = false;
    stopButton.hidden = true;
    cancelButton.hidden = true;
    timer.hidden = true;
    clearPreview();
    status.textContent = "Enregistrement annulé.";
  });

  const form = audioInput.closest("form");
  if (form) {
    form.addEventListener("submit", (event) => {
      if (recorder && recorder.state === "recording") {
        event.preventDefault();
        status.textContent = "Terminez ou annulez l’enregistrement avant d’envoyer.";
        return;
      }
      if (!voicePanel.hidden && !audioInput.files?.length) {
        event.preventDefault();
        status.textContent = "Enregistrez ou ajoutez un message vocal avant d’envoyer.";
      }
    });
  }
});
