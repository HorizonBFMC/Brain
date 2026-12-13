import ast
import os
import time
from datetime import datetime

from src.templates.threadwithstop import ThreadWithStop
from src.utils.messages.allMessages import ImuData, CurrentSpeed, CurrentSteer, SpeedMotor, SteerMotor
from src.utils.messages.messageHandlerSubscriber import messageHandlerSubscriber
from src.utils.logConfig import get_logger

# ---------------------------------------------------------------- constants ("#define")
LOG_ROOT          = os.path.join("runtime", "temp", "datalogs")
IMU_FILE          = "imu.csv"
SPEED_FILE        = "speed.csv"
CMD_FILE          = "commands.csv"

IMU_HEADER        = "t_epoch,t_rel,roll,pitch,yaw,accelx,accely,accelz\n"
SPEED_HEADER      = "t_epoch,t_rel,current_speed,current_steer\n"
CMD_HEADER        = "t_epoch,t_rel,speed_cmd,steer_cmd\n"

IMU_KEYS          = ("roll", "pitch", "yaw", "accelx", "accely", "accelz")
FLUSH_PERIOD_S    = 1.0
THREAD_PAUSE_S    = 0.005


class threadDataLogger(ThreadWithStop):
    """
    Records IMU, measured speed/steer and drive commands to CSV files.
    One folder per Brain start: runtime/temp/datalogs/<YYYYmmdd_HHMMSS>/

        imu.csv       t_epoch, t_rel, roll, pitch, yaw, accelx, accely, accelz
        speed.csv     t_epoch, t_rel, current_speed, current_steer   (reported by the Nucleo)
        commands.csv  t_epoch, t_rel, speed_cmd, steer_cmd           (what was commanded)

    Args:
        queueList (dictionary of multiprocessing.queues.Queue): Dictionary of queues where the ID is the type of messages.
        debugging (bool, optional): A flag for debugging. Defaults to False.
    """

    # ------------------------------------------------------------ init
    def __init__(self, queueList, debugging=False):
        self.queuesList = queueList
        self.debugging  = debugging
        self.logger     = get_logger("DataLogger")

        self.t0         = time.monotonic()
        self.lastFlush  = self.t0
        self.lastSpeed  = ""          # "" = not received yet (empty CSV cell)
        self.lastSteer  = ""

        self.imuFile    = None
        self.speedFile  = None
        self.cmdFile    = None

        self.subscribe()
        super(threadDataLogger, self).__init__(pause=THREAD_PAUSE_S)
        self.open_files()

    # ------------------------------------------------------------ subscribe
    def subscribe(self):
        """FIFO subscribers: we want every sample, not only the last one."""
        self.imuSub      = messageHandlerSubscriber(self.queuesList, ImuData,      "fifo", True)
        self.speedSub    = messageHandlerSubscriber(self.queuesList, CurrentSpeed, "fifo", True)
        self.steerSub    = messageHandlerSubscriber(self.queuesList, CurrentSteer, "fifo", True)
        self.speedCmdSub = messageHandlerSubscriber(self.queuesList, SpeedMotor,   "fifo", True)
        self.steerCmdSub = messageHandlerSubscriber(self.queuesList, SteerMotor,   "fifo", True)

    # ------------------------------------------------------------ open_files
    def open_files(self):
        """Create the run folder and open the three CSV files with their header."""
        stamp       = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.outDir = os.path.join(LOG_ROOT, stamp)
        os.makedirs(self.outDir, exist_ok=True)

        self.imuFile   = open(os.path.join(self.outDir, IMU_FILE),   "w", newline="")
        self.speedFile = open(os.path.join(self.outDir, SPEED_FILE), "w", newline="")
        self.cmdFile   = open(os.path.join(self.outDir, CMD_FILE),   "w", newline="")

        self.imuFile.write(IMU_HEADER)
        self.speedFile.write(SPEED_HEADER)
        self.cmdFile.write(CMD_HEADER)

        self.logger.info("Logging to %s" % self.outDir)

    # ------------------------------------------------------------ helpers
    def timestamp(self):
        """Returns "t_epoch,t_rel" (seconds, 4 decimals)."""
        return "%.4f,%.4f" % (time.time(), time.monotonic() - self.t0)

    def to_float_str(self, value):
        """float -> "%g" text, anything invalid -> "" (empty CSV cell)."""
        try:
            return "%g" % float(value)
        except (TypeError, ValueError):
            return ""

    # ------------------------------------------------------------ one function per message
    def log_imu(self, raw):
        """ImuData arrives as str(dict) with string values: "{'roll': '1.0', ...}"."""
        try:
            data = ast.literal_eval(raw) if isinstance(raw, str) else dict(raw)
            values = []
            for key in IMU_KEYS:
                values.append("%g" % float(data[key]))
        except Exception as e:
            self.logger.warning("Could not parse IMU message %r (%s)" % (raw, e))
            return
        self.imuFile.write("%s,%s\n" % (self.timestamp(), ",".join(values)))

    def log_speed(self, speed):
        self.lastSpeed = self.to_float_str(speed)
        self.speedFile.write("%s,%s,%s\n" % (self.timestamp(), self.lastSpeed, self.lastSteer))

    def log_steer(self, steer):
        self.lastSteer = self.to_float_str(steer)
        self.speedFile.write("%s,%s,%s\n" % (self.timestamp(), self.lastSpeed, self.lastSteer))

    def log_speed_cmd(self, cmd):
        self.cmdFile.write("%s,%s,\n" % (self.timestamp(), self.to_float_str(cmd)))

    def log_steer_cmd(self, cmd):
        self.cmdFile.write("%s,,%s\n" % (self.timestamp(), self.to_float_str(cmd)))

    # ------------------------------------------------------------ main loop
    def thread_work(self):
        """Drain every queue, then flush about once per second."""
        msg = self.imuSub.receive()
        while msg is not None:
            self.log_imu(msg)
            msg = self.imuSub.receive()

        msg = self.speedSub.receive()
        while msg is not None:
            self.log_speed(msg)
            msg = self.speedSub.receive()

        msg = self.steerSub.receive()
        while msg is not None:
            self.log_steer(msg)
            msg = self.steerSub.receive()

        msg = self.speedCmdSub.receive()
        while msg is not None:
            self.log_speed_cmd(msg)
            msg = self.speedCmdSub.receive()

        msg = self.steerCmdSub.receive()
        while msg is not None:
            self.log_steer_cmd(msg)
            msg = self.steerCmdSub.receive()

        now = time.monotonic()
        if now - self.lastFlush > FLUSH_PERIOD_S:
            self.imuFile.flush()
            self.speedFile.flush()
            self.cmdFile.flush()
            self.lastFlush = now

    # ------------------------------------------------------------ stop
    def stop(self):
        """Flush and close all files (called when Brain stops)."""
        super(threadDataLogger, self).stop()
        for f in (self.imuFile, self.speedFile, self.cmdFile):
            if f is not None:
                try:
                    f.flush()
                    f.close()
                except Exception:
                    pass
