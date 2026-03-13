import pyaudio
import threading
import wave
import os
class SoundRecorderThread(threading.Thread):
    def __init__(self):
        # Call the constructor of the parent class (threading.Thread)
        threading.Thread.__init__(self)
        
        # Initialize some default parameters for recording audio
        self.recording = False
        self.frames = []
        self.should_stop = False
        self.CHUNK = 1024 #buffer
        self.FORMAT = pyaudio.paInt16
        self.CHANNELS = 1
        self.RATE = 44100

    def run(self):
        audio = pyaudio.PyAudio()
        # Open a stream for recording audio with the default input device
        stream = audio.open(format=self.FORMAT, channels=self.CHANNELS,
                            rate=self.RATE, input=True,
                            frames_per_buffer=self.CHUNK)
        # Continuously read audio data from the stream and append it to self.frames
        while not self.should_stop:
            data = stream.read(self.CHUNK)
            if self.recording == True:
                self.frames.append(data)
            
        # Stop the stream and close it
        stream.stop_stream()
        stream.close()
        audio.terminate()

    # Set the should_stop flag to True, which will cause the recording loop to exit
    def shutdown(self):
        self.should_stop = True
    
    def startRecording(self):
        self.frames = []
        
        self.recording = True
    
    def stopRecording(self):
        self.recording = False

    # Return the list of recorded audio frames
    def get_frames(self):
        return self.frames

# Function that saves recordings
    def saveSample(self, directory,today,wood,process,pinhole):
        # Make it the right name
        filename_t = os.path.join(directory+"\\"+str(today)+str(wood), f"{today}{wood}{process}{pinhole}.wav")
        if not self.CheckIfFolderExist(directory+"\\"+str(today)+str(wood)):
                self.MakeNewFolder(directory+"\\"+str(today)+str(wood))
        
        with wave.open(filename_t, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b''.join(self.frames))
        
        if not self.CheckIfFolderExist("dashboard"):
                self.MakeNewFolder("dashboard")
        filename_t = os.path.join("dashboard\\", f"Audio.wav")
        with wave.open(filename_t, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(44100)
            wf.writeframes(b''.join(self.frames))
        

    def MakeNewFolder(self,foldername):       
        path = foldername
        try:
            os.makedirs(path)
        except OSError:
            print("Creation of the directory %s failed" % path)
        else:
            print ("Successfully created the directory %s " % path)

    def CheckIfFolderExist(self, foldername):
        isdir = os.path.isdir(foldername)
        return isdir