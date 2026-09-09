# AAU KUKA Screwing Cell — program guide

This project automates repeated screwing operations on a grid of positions in a wood workpiece and collects measurements for each screw. A Python desktop application coordinates a KUKA iiwa and a PLC, while saving robot measurements, screwdriver measurements, and microphone audio. The labels and recordings make it suitable for collecting normal and abnormal process examples for later analysis or machine learning. The main application does not train or run an AI model.

This guide describes the supplied source, inspected on 8 September 2026. No hardware was connected and no robot or PLC commands were executed. It complements the existing [operating guide](Guide/README.md); it is an explanation of the software, not a commissioned operating procedure.

## 1. The three cooperating parts

```mermaid
flowchart LR
    Operator[Operator] --> GUI[Python GUI: main_program.py]
    GUI -->|TCP commands, port 30003| Robot[Sunrise Java RobotApplication]
    Robot -->|Position screwdriver| Iiwa[KUKA iiwa]
    GUI -->|Snap7: DB102 commands| PLC[PLC]
    PLC --> Driver[Screwdriver and fixture]
    PLC -->|DB101 measurements| Files[CSV and WAV recordings]
    UDP[Sunrise BackgroundTaskudp] -->|UDP robot measurements| Files
    Mic[PC microphone] --> Files
```

| Part | Responsibility | Main source |
|---|---|---|
| Python PC application | Operator interface, sequence orchestration, recording and sample labels | [main_program.py](main_program.py), [main_scene.py](main_scene.py) |
| Sunrise Java application | Home, approach a selected hole, enter the working position, retract | `Sunrise-project.zip → Sunrise-projekt/src/screwningcell/RobotApplication.java` |
| Sunrise background task | Transmit flange pose and external force/torque measurements | `src/udpServerApplication/BackgroundTaskudp.java` inside the ZIP |
| PLC and screwdriver controller | Execute the selected screwing recipe, operate fixture, provide process measurements and result codes | Python interface: [cmd_plc.py](cmd_plc.py); the underlying PLC logic is not supplied here |

The robot moves the tool to the screw location. The PLC starts the screwdriver. The Java screwing application does not rotate a robot joint to drive the screw and does not use the recorded forces to adjust its motion. A separate impedance demonstration exists in the archive, but the main screwing sequence does not call it.

## 2. Important: the ZIP contains two versions

The archive contains both `Sunrise-projekt/` and `Sunrise-projekt/Sunrise-projekt/`. They are not identical. Nothing in the supplied PC code proves which one is deployed on the robot.

| Setting or behavior | Outer project | Nested project |
|---|---|---|
| Row spacing (`spaceing_x`) | 26 mm | 32 mm |
| Hole spacing within a row (`spaceing_y`) | 26 mm | 26 mm |
| Approach/retract offset along local X of `/PinHole1` | +100 mm | +50 mm |
| Working offset along that local X | −11 mm | −30 mm |
| Linear approach/working/retract velocity setting | 60 mm/s | 80 mm/s |
| Command `1000` when away from home | PTP directly to home | First LIN to local X = +80 mm above the currently indexed location at 60 mm/s, then PTP home |
| `/PinHole1` saved Y coordinate | Approximately 690.756 mm | 685.8 mm |

`StationSetup.cat` also differs. Both copies include RoboticsAPI libraries/Javadoc named `1.15.2.15`; this is evidence of the bundled API version, not proof of the controller's current installed software. The local knowledge base's Sunrise 1.17 manual is used below only as a clearly versioned explanatory reference.

The following sequence applies to both copies; numerical differences are listed above. Do not select a copy for deployment based on its directory nesting alone.

## 3. What happens from startup through a batch

### Startup

On the robot, `RobotApplication.initialize()` attaches the configured `ScrewdriverTool` to the iiwa flange. `run()` sets a custom home position and moves there if the robot is not already home, **before accepting the PC connection**. Starting this Java application can therefore cause motion without pressing a GUI motion button.

The home joint angles written in the source, in degrees, are:

`[-53.31, -4.31, -2.82, 107.77, 62.56, 42.73, -55.44]`

Home and ready/approach PTP moves use a relative joint velocity setting of `0.30`. This is a programmed relative setting, not a guarantee of actual speed or path clearance.

On the PC, `main_program.py` constructs the TCP robot connection, starts the UDP receiver, connects the PLC and starts its recording thread, then starts the microphone thread. It constructs the GUI and briefly samples PLC and robot data to populate the initial data-status indicators. Startup consequently needs the configured network endpoints; it is not an offline viewer.

Source: Java `RobotApplication`, lines 97–128; [main_program.py](main_program.py); [main_scene.py](main_scene.py), initialization.

### Getting ready

The GUI's **Get Ready** action calls robot homing and then sends the ready/approach command sequence. The robot moves to `/Ready`, then `/Approach`. These are taught frames stored in `RoboticsAPI.data.xml`.

The GUI sets its own readiness flags after the calls return. Those flags are software bookkeeping; they do not independently establish fixture state, tool calibration, or successful physical positioning.

### One screw, repeated for the requested count

1. Convert the next absolute screw number into a row and a hole index.
2. Send that selection to the robot.
3. Move linearly to the selected hole's approach point.
4. Move linearly to its working position; wait for the robot reply.
5. Set the PLC start bit.
6. Start saving PLC samples, robot samples, and microphone buffers.
7. Wait while the PLC recording thread reports the start bit is still active.
8. Stop and save the three measurement streams as four files.
9. Tell the robot to retract to the hole's approach point.
10. Read/display the PLC state and reason codes, update the screw counter, and continue.

At normal batch completion, the robot remains at the final hole's retract position. The loop does not automatically home the robot or release the fixture.

Source: [main_scene.py](main_scene.py), `runNumberOfScrewings()`, lines 285–403. Recording begins after the PLC start command, so the very beginning of the process may precede recording.

## 4. How the robot selects positions

The GUI divides the workpiece into four rows of 30 screws: up to 120 positions. The absolute screw number shown to the operator is one-based, while the transmitted row and hole indices are zero-based.

| Absolute screw number | Robot row | Robot hole index |
|---|---|---|
| 1–30 | 0 | 0–29 |
| 31–60 | 1 | 0–29 |
| 61–90 | 2 | 0–29 |
| 91–120 | 3 | 0–29 |

For absolute screw number `n`, the intended mapping is `row = (n−1)//30`, `hole = (n−1)%30`. An absolute counter of 30 means the next operation is screw 31, row 1, hole 0.

The robot constructs a child frame relative to `/PinHole1` with translation:

`(local X, local Y, local Z) = (approach_or_work_offset, hole × 26, row × row_spacing)`

The variable names in Java are misleading: the call is `new Frame(parent, z, y, x, 0, 0, 0)`. The variable named `z` supplies the frame's **X** translation. These offsets follow the rotated `/PinHole1` axes; they are not offsets along world Z simply because the code calls the variable `z`.

The configured tool's default motion frame is `/ToolFrame`, with a saved translation of `(-245.3, 11.1, 110.5)` mm from the tool root and zero rotation. Calibration, load data, frame orientation, and actual fixture location are essential to interpreting the path. These values describe the archive, not verified physical measurements.

Source: Java `RobotApplication`, outer lines 248–315; `RoboticsAPI.data.xml`, `ScrewdriverTool` and `/PinHole1`. Sunrise 1.17 SI V2 §16.6.3, printed p. 418, describes LIN as linear motion to a Cartesian endpoint; §16.6.1, printed p. 416, explains that `move(...)` waits for motion execution before proceeding. This explains why the replies follow each normal motion call.

## 5. PC-to-robot command protocol

The PC connects to `192.168.1.50:30003` over TCP. Requests are text terminated by a newline. Java replies are plain text without a newline. The state variable `sfc` means commands must arrive in the expected order.

| Request | Expected state | Action | Reply / next state |
|---|---|---|---|
| `1000` | Handled before the state switch | Reset sequence and home; see version differences | `home`; state 0 |
| `5` | 0 | PTP to `/Ready` | `ready`; state 10 |
| `6` | 10 | PTP to `/Approach` | `approach`; state 15 |
| `10,hole,row` | 15 | Store selected indices; no motion | `pinhole,hole,row`; state 20 |
| `7` | 20 | LIN to selected approach position | `pinhole1`; state 30 |
| `8` | 30 | LIN to working position | `pinhole2`; state 40 |
| `9` | 40 | LIN back to approach position | `pinhole1`; state 15 |

The Python wrapper chains `10 → 7 → 8` in `moveToPinHole()`, `5 → 6` in `getRobotReady()`, and sends `9` in the misspelled method `modeUpFromPinHole()`.

There is no equipment-stop command in this protocol. Wrong-state commands can receive no reply. Java checks upper bounds but does not reject negative indices, and accepts hole index 30 even though the GUI's normal mapping uses 0–29. The PC assumes one `recv()` returns a complete reply, which TCP does not guarantee.

Source: [cmd_robot.py](cmd_robot.py), lines 5–61; Java `RobotApplication`, outer lines 175–346 and 357–445.

## 6. PLC interface and results

The PC uses Snap7 to connect to `192.168.1.1`, rack 0, slot 1. The project README reports testing with python-snap7 1.4.1. PLC DB numbers and addresses are hard-coded.

| Address | Meaning in Python |
|---|---|
| DB102 byte 0, bit 0 | Start screwing; also polled to determine recording completion |
| DB102 byte 0, bit 1 | Reset machine |
| DB102 byte 0, bit 2 | Fixture command |
| DB102 byte 0, bit 3 | Reset screwdriver |
| DB102 byte 1 | Screwing program ID, unsigned byte |
| DB102 byte 2 | Process state code |
| DB102 byte 3 | Process reason code |
| DB101 byte 574 | Depth, read as 32-bit float |
| DB101 byte 786 | Torque, read as 32-bit float |
| DB101 bytes 838 / 842 / 846 | Angle / angular velocity / angular acceleration, each read as 32-bit float |

The Python program-selection method describes 1 as normal, 2 as undertightening, and 3 as overtightening. Exact recipe parameters and whether these labels match the installed PLC cannot be established without the PLC/screwdriver configuration. Some comments say `Lreal`, but the actual measurement reads use four-byte `get_real` values.

The GUI source defines state names: 0 not started, 1 started, 2 success, 3 over-screwed, 4 under-screwed, 5 cancelled, 6 error. Reason names are: 0 N/A, 1 timeout before crawl, 2 timeout crawling, 3 standstill, 4 max turns, 5 rising max, 6 rising/falling, 7 max position. The active loop displays numeric codes; it does not branch on success versus failure before the next screw.

The Python code sets start/reset bits high and relies on external logic for their subsequent handling. The underlying PLC program, recipe implementation, screw feeding, and safety interlocks cannot be reconstructed from this interface alone.

Source: [cmd_plc.py](cmd_plc.py), lines 37–199; [main_scene.py](main_scene.py), enums and batch loop.

## 7. What the GUI fields mean

| Control or field | Effect |
|---|---|
| Number of Process | Number of screws requested in this batch; initial value 5 |
| Absolute Screwing Number | Already-completed position count; determines where the next batch starts |
| Current Screwing Number | Displays progress within the batch |
| Date and Wood Number | Identify the output directory and sample names |
| Process type | User-supplied label included in filenames |
| Screwing Program ID / set button | Writes the selected PLC recipe number |
| Home Robot | Sends the home command and clears `operation_ready` |
| Get Ready | Home, then `/Ready`, then `/Approach` |
| Start Screwing | Starts the batch thread when GUI flags permit |
| Fixture controls | Write DB102 bit 0.2; button text and callback names are inverted, so physical polarity needs checking |
| Robot/PLC Data Status | Basic checks that sample tables contain data |
| Edit Sample | Opens the rename/delete interface |

The text in [program_text/screw_types_info.txt](program_text/screw_types_info.txt) defines A as normal and B as abnormal, including examples such as under/over-screwing or a missing/slipped screw. Changing this label does not itself change the screwdriver recipe or classify a result automatically.

## 8. Recorded data and filenames

For each screw, files are saved relative to the PC process's working directory:

```text
data/<date><wood>/
    <date><wood><label><screw>.csv
    <date><wood><label><screw>forces.csv
    <date><wood><label><screw>screwdriver.csv
    <date><wood><label><screw>.wav
```

For example, date `08092026`, wood `2`, label `A`, and screw `31` produce basename `080920262A31` inside `data/080920262/`. Reusing the same identifiers can overwrite existing recordings.

| File | Contents | Time information |
|---|---|---|
| Plain `.csv` | `X,Y,Z,A,B,C,time` from robot flange pose | Elapsed PC receipt time in **milliseconds** |
| `forces.csv` | `F,G,time`; two vector fields parsed from the robot force/torque text | Elapsed PC receipt time in **milliseconds** |
| `screwdriver.csv` | `time,depth,torque,angle,angle_velocity,angle_acceleration` | Elapsed PC sampling time in **seconds** |
| `.wav` | Default PC audio input, mono, 16-bit, 44,100 Hz | Audio sample index; no shared timestamp column |

The UDP task requests external force/torque at the **flange**, expressed using the world frame, and also sends the **flange pose**. The project README's shorthand “TCP pose” should not be interpreted as a logged screwdriver-tip pose. `F` and `G` are labels assigned by Python to the first and second bracketed vectors, not explicit named components in a structured wire format. Verify the API text format before relying on their interpretation or units in an analysis pipeline. The PLC CSV does not declare engineering units or scaling.

Robot streaming is scheduled at a best-effort 10 ms period. PLC sampling targets approximately 10 ms but performs sequential network reads. Neither path establishes deterministic 100 Hz acquisition. The streams start separately, use PC timing, and have no common hardware timestamp or sequence number. Convert time units and align streams before comparing events; equal row numbers are not proof of simultaneous measurements.

The latest sample also overwrites `dashboard/RobotPoses.csv`, `RobotForces.csv`, `Screwdriver.csv`, and `Audio.wav`. This folder contains exported data; the main application does not launch a separate dashboard server.

Sources: [data_robot.py](data_robot.py); [data_sound.py](data_sound.py); [cmd_plc.py](cmd_plc.py); Java `BackgroundTaskudp`, lines 88–118. Supplied dashboard CSV headers were checked against these writers.

### Editing samples

The active edit screen renames all four sample files when changing a label. Its delete action removes the three CSV files but leaves the WAV file. Rename operations are sequential, so a failure can leave only part of a sample renamed. Its status indication also has inconsistent success/error handling. Check the files themselves after editing; do not treat the color alone as confirmation.

Source: [change_label_scene.py](change_label_scene.py), lines 72–154.

## 9. Limitations that affect how to understand this program

- **“Stop Operation” does not stop the batch or equipment.** It only changes `operation_running` and a GUI color. The batch loop does not test that flag, and the callback sends no stop request to either robot or PLC. It must not be relied upon as a physical stop.
- **The running flag is cleared after every screw.** The remaining batch can still be executing while the GUI allows another batch thread to start. This can cause competing socket commands and recordings.
- **Completion means the PLC start bit cleared.** There is no independent success handshake or timeout in that wait loop. A communication/thread failure can leave the loop waiting; a failed process does not automatically stop subsequent screws.
- **Readiness/data colors are limited checks.** They are not validated machine-state or safety indicators. Empty-table checks do not establish fresh, complete, correctly parsed measurements.
- **Input validation and recovery are limited.** Invalid counts, indices, identifiers, socket replies, and missing connections are not handled consistently. The over-120 early return also bypasses normal end-of-batch status cleanup.
- **The UDP connection is simple.** The robot remembers the first sender address/port and streams to it. Initial reception has a 90-second timeout; the task closes its socket on receive failure without a complete socket-recreation path. This helps explain the existing guide's background-task restart advice.

These observations come from the supplied code, not a hardware acceptance test. No fixes were applied while producing this guide.

## 10. Where to read next in the project

| File | What to look for |
|---|---|
| [main_program.py](main_program.py) | Application startup, shared robot/PLC/recording objects, screen selection |
| [main_scene.py](main_scene.py) | Operator controls and complete screwing loop |
| [cmd_robot.py](cmd_robot.py) | TCP command/reply sequence |
| [cmd_plc.py](cmd_plc.py) | PLC address map, recording, process commands |
| [data_robot.py](data_robot.py) | UDP parsing, robot CSV files |
| [data_sound.py](data_sound.py) | Audio acquisition and WAV export |
| [change_label_scene.py](change_label_scene.py) | Active sample renaming/deletion |
| [Sunrise-project.zip](Sunrise-project.zip) | Two Sunrise project copies, Java source, frames/tool data and configuration |
| ZIP: `src/application/Impedance.java` | Separate impedance-hold demonstration; not part of the main screwing loop |
| ZIP: `src/testApplication/TestRobotApplication.java` | Separate motion test application |
| ZIP: `src/udpServerApplication/UdpServerRobotApplication.java` | Separate UDP example; the cyclic background task is the streaming component described above |
| [Guide/README.md](Guide/README.md) | Existing physical-cell setup instructions and photographs |

The remaining standalone Python test/older-cell scripts are not the entry point for the workflow described here. Start source study with `main_program.py → main_scene.py → cmd_robot.py/cmd_plc.py`, then match the TCP commands to Java's `switch(sfc)`.

To turn this source explanation into an accurate guide for the installed cell, the unresolved facts are the deployed ZIP variant, actual controller/API version, verified tool/frame/load configuration, PLC recipe and interlock logic, and measurement units. The source already explains the coordination and data collection; those physical and controller details require the corresponding installation records or project configuration.
