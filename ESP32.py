# ESP32 除湿监测设备 BLE低功耗温湿度采集代码
# 硬件：ESP32 + DHT11温湿度传感器
# 功能：温湿度采集、凝露预警、BLE蓝牙数据传输、深度休眠低功耗控制

from machine import Pin, deepsleep, UART
import dht
import bluetooth
from bluetooth import BLE
import time
from micropython import const

# -------------------------- 引脚及参数定义 --------------------------
DHTPIN = const(4)                # 温湿度传感器数据引脚(GPIO4)
BLE_NAME = "ESP32_Dehumidify"    # BLE设备名称(用于网关识别)
SLEEP_TIME_MS = const(30000)     # 休眠时间(30000ms = 30s,可直接调整)
POWER_CTRL_PIN = const(5)        # 传感器电源控制引脚(GPIO5)

# -------------------------- 全局变量与BLE UUID定义 --------------------------
device_connected = False    # BLE连接状态标识
ble = None                  # BLE核心对象
tx_characteristic = None    # BLE数据收发特征值对象

SERVICE_UUID = bluetooth.UUID("0000ffe0-0000-1000-8000-00805f9b34fb")
CHAR_UUID = bluetooth.UUID("0000ffe1-0000-1000-8000-00805f9b34fb")
CCCD_UUID = bluetooth.UUID(0x2902)  # BLE通知必备的2902描述符

# -------------------------- BLE事件回调函数 --------------------------
def ble_irq_handler(event, data):
    global device_connected, ble
    if event == 1:  # _IRQ_CENTRAL_CONNECT
        conn_handle, addr_type, addr = data
        device_connected = True
        print("BLE设备已连接")
    elif event == 2:  # _IRQ_CENTRAL_DISCONNECT
        conn_handle, addr_type, addr = data
        device_connected = False
        print("BLE已断开，重启广播等待重连")
        start_ble_advertising()
    elif event == 3:  # _IRQ_GATTS_WRITE
        conn_handle, value_handle = data
        pass

# -------------------------- BLE广播配置 --------------------------
def start_ble_advertising():
    global ble
    adv_name = bytes(BLE_NAME, 'utf-8')
    adv_data = bytearray([len(adv_name)+1, 0x09]) + adv_name
    scan_data = bytearray(b'\x03\x03') + SERVICE_UUID
    ble.gap_advertise(100, adv_data=adv_data, scan_data=scan_data)

# -------------------------- BLE初始化函数 --------------------------
def init_ble():
    global ble, tx_characteristic
    ble = BLE()
    ble.active(True)
    ble.irq(ble_irq_handler)
    char_config = (
        (CHAR_UUID, bluetooth.FLAG_READ | bluetooth.FLAG_WRITE | bluetooth.FLAG_NOTIFY,
         ((CCCD_UUID, bluetooth.FLAG_READ | bluetooth.FLAG_WRITE),)),
    )
    service_config = ((SERVICE_UUID, char_config),)
    ((tx_characteristic,),) = ble.gatts_register_services(service_config)
    start_ble_advertising()

# -------------------------- 数据采集函数 --------------------------
def collect_sensor_data():
    dht_sensor = dht.DHT11(Pin(DHTPIN))
    temperature = 0.0
    humidity = 0.0
    try:
        dht_sensor.measure()
        temperature = dht_sensor.temperature()
        humidity = dht_sensor.humidity()
    except OSError:
        print("传感器读取失败")
    dew_state = "正常"
    if humidity > 85.0 and temperature < 25.0:
        dew_state = "预警"
    output_data = f"{temperature},{humidity},{dew_state}"
    return output_data

# -------------------------- 低功耗休眠函数 --------------------------
def enter_low_power():
    power_pin = Pin(POWER_CTRL_PIN, Pin.OUT)
    power_pin.value(0)
    deepsleep(SLEEP_TIME_MS * 1000)

# -------------------------- 主程序初始化 --------------------------
def setup():
    UART(0, 115200)
    power_pin = Pin(POWER_CTRL_PIN, Pin.OUT)
    power_pin.value(1)
    time.sleep(2)
    init_ble()
    print("设备初始化完成，等待BLE连接")

# -------------------------- 主循环 --------------------------
def loop():
    global device_connected, ble, tx_characteristic
    if device_connected:
        sensor_data = collect_sensor_data()
        ble.gatts_write(tx_characteristic, sensor_data.encode('utf-8'))
        ble.gatts_notify(0, tx_characteristic)
        print(f"传输数据: {sensor_data}")
    enter_low_power()

# -------------------------- 程序入口 --------------------------
if __name__ == "__main__":
    setup()
    while True:
        loop()
        time.sleep(1)