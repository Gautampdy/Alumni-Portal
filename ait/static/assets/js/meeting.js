// Getting Elements from DOM
const joinButton = document.getElementById("joinBtn");
const leaveButton = document.getElementById("leaveBtn");
const toggleMicButton = document.getElementById("toggleMicBtn");
const toggleWebCamButton = document.getElementById("toggleWebCamBtn");
const createButton = document.getElementById("createMeetingBtn");
const videoContainer = document.getElementById("videoContainer");
const textDiv = document.getElementById("textDiv");

// Declare Variables
let meeting = null;
let meetingId = "";
let isMicOn = false;
let isWebCamOn = false;

// Initialize meeting
function initializeMeeting() {
  // Check if meetingId is available
  if (!meetingId) {
    alert("Meeting ID is empty. Please try again.");
    document.getElementById("join-screen").style.display = "block";
    textDiv.style.display = "none";
    return;
  }

  // Configure VideoSDK with token
  window.VideoSDK.config(TOKEN);

  meeting = window.VideoSDK.initMeeting({
    meetingId: meetingId, // required
    name: "User", // required - you can change this to any name
    micEnabled: true, // optional, default: true
    webcamEnabled: true, // optional, default: true
  });

  meeting.join();
  console.log("Joining meeting with ID:", meetingId);

  // Creating local participant
  createLocalParticipant();

  // Setting local participant stream
  meeting.localParticipant.on("stream-enabled", (stream) => {
    setTrack(stream, null, meeting.localParticipant, true);
  });

  // meeting joined event
  meeting.on("meeting-joined", () => {
    textDiv.style.display = "none";
    document.getElementById("grid-screen").style.display = "block";
    document.getElementById(
      "meetingIdHeading"
    ).textContent = `Meeting Id: ${meetingId}`;
    console.log("Successfully joined meeting:", meetingId);
  });

  // meeting left event
  meeting.on("meeting-left", () => {
    videoContainer.innerHTML = "";
    document.getElementById("grid-screen").style.display = "none";
    document.getElementById("join-screen").style.display = "block";
  });

  // Remote participants Event
  // participant joined
  meeting.on("participant-joined", (participant) => {
    let videoElement = createVideoElement(
      participant.id,
      participant.displayName
    );
    let audioElement = createAudioElement(participant.id);

    participant.on("stream-enabled", (stream) => {
      setTrack(stream, audioElement, participant, false);
    });
    
    // Handle when participant disables a stream
    participant.on("stream-disabled", (stream) => {
      if (stream.kind === "video") {
        let videoElm = document.getElementById(`v-${participant.id}`);
        videoElm.srcObject = null;
      }
    });
    
    videoContainer.appendChild(videoElement);
    videoContainer.appendChild(audioElement);
  });

  // participant left
  meeting.on("participant-left", (participant) => {
    let vElement = document.getElementById(`f-${participant.id}`);
    vElement.remove(vElement);

    let aElement = document.getElementById(`a-${participant.id}`);
    aElement.remove(aElement);
  });
}

function createVideoElement(pId, name) {
  let videoFrame = document.createElement("div");
  videoFrame.setAttribute("id", `f-${pId}`);
  videoFrame.style.margin = "10px";
  videoFrame.style.padding = "10px";
  videoFrame.style.border = "1px solid #ccc";
  videoFrame.style.borderRadius = "5px";

  //create video
  let videoElement = document.createElement("video");
  videoElement.classList.add("video-frame");
  videoElement.setAttribute("id", `v-${pId}`);
  videoElement.setAttribute("playsinline", true);
  videoElement.setAttribute("width", "300");
  videoFrame.appendChild(videoElement);

  let displayName = document.createElement("div");
  displayName.innerHTML = `Name : ${name}`;
  displayName.style.textAlign = "center";
  displayName.style.padding = "5px 0";

  videoFrame.appendChild(displayName);
  return videoFrame;
}

function createAudioElement(pId) {
  let audioElement = document.createElement("audio");
  audioElement.setAttribute("autoPlay", "false");
  audioElement.setAttribute("playsInline", "true");
  audioElement.setAttribute("controls", "false");
  audioElement.setAttribute("id", `a-${pId}`);
  audioElement.style.display = "none";
  return audioElement;
}

function createLocalParticipant() {
  let localParticipant = createVideoElement(
    meeting.localParticipant.id,
    meeting.localParticipant.displayName
  );
  videoContainer.appendChild(localParticipant);
}

function setTrack(stream, audioElement, participant, isLocal) {
  if (stream.kind == "video") {
    isWebCamOn = true;
    const mediaStream = new MediaStream();
    mediaStream.addTrack(stream.track);
    let videoElm = document.getElementById(`v-${participant.id}`);
    videoElm.srcObject = mediaStream;
    videoElm
      .play()
      .catch((error) =>
        console.error("videoElem.current.play() failed", error)
      );
  }
  if (stream.kind == "audio") {
    if (isLocal) {
      isMicOn = true;
    } else {
      const mediaStream = new MediaStream();
      mediaStream.addTrack(stream.track);
      audioElement.srcObject = mediaStream;
      audioElement
        .play()
        .catch((error) => console.error("audioElem.play() failed", error));
    }
  }
}

// Join Meeting Button Event Listener
joinButton.addEventListener("click", async () => {
  let inputMeetingId = document.getElementById("meetingIdTxt").value.trim();
  if (!inputMeetingId) {
    alert("Please enter a meeting ID");
    return;
  }
  
  document.getElementById("join-screen").style.display = "none";
  textDiv.textContent = "Joining the meeting...";
  textDiv.style.display = "block";

  meetingId = inputMeetingId;
  console.log("Attempting to join meeting with ID:", meetingId);
  
  initializeMeeting();
});

// Create Meeting Button Event Listener
createButton.addEventListener("click", async () => {
  document.getElementById("join-screen").style.display = "none";
  textDiv.textContent = "Please wait, we are creating and joining the meeting";
  textDiv.style.display = "block";

  try {
    // API call to create meeting
    const url = `https://api.videosdk.live/v2/rooms`;
    const options = {
      method: "POST",
      headers: { Authorization: TOKEN, "Content-Type": "application/json" },
    };

    console.log("Creating new meeting...");
    const response = await fetch(url, options);
    
    if (!response.ok) {
      throw new Error(`HTTP error! Status: ${response.status}`);
    }
    
    const data = await response.json();
    console.log("API response:", data);
    
    if (!data.roomId) {
      throw new Error("No roomId received from API");
    }
    
    meetingId = data.roomId;
    console.log("Meeting created with ID:", meetingId);
    
    initializeMeeting();
  } catch (error) {
    console.error("Error creating meeting:", error);
    alert("Error creating meeting: " + error.message);
    document.getElementById("join-screen").style.display = "block";
    textDiv.style.display = "none";
  }
});

// Leave Meeting Button Event Listener
leaveButton.addEventListener("click", () => {
  if (meeting) {
    meeting.leave();
  }
});

// Toggle Mic Button Event Listener
toggleMicButton.addEventListener("click", () => {
  if (meeting) {
    if (isMicOn) {
      meeting.muteMic();  // Updated to match VideoSDK documentation
      isMicOn = false;
      toggleMicButton.textContent = "Unmute Mic";
    } else {
      meeting.unmuteMic();  // Updated to match VideoSDK documentation
      isMicOn = true;
      toggleMicButton.textContent = "Mute Mic";
    }
  }
});

// Toggle WebCam Button Event Listener
toggleWebCamButton.addEventListener("click", () => {
  if (meeting) {
    if (isWebCamOn) {
      meeting.disableWebcam();
      isWebCamOn = false;
      toggleWebCamButton.textContent = "Turn On Camera";
      
      // Hide local video element when webcam is disabled
      let vElement = document.getElementById(`f-${meeting.localParticipant.id}`);
      if (vElement) {
        vElement.style.display = "none";
      }
    } else {
      meeting.enableWebcam();
      isWebCamOn = true;
      toggleWebCamButton.textContent = "Turn Off Camera";
      
      // Show local video element when webcam is enabled
      let vElement = document.getElementById(`f-${meeting.localParticipant.id}`);
      if (vElement) {
        vElement.style.display = "block";
      }
    }
  }
});