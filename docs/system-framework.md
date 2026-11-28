# 系统架构

## 版本

| Version | Release Date | Description |
| :------- | :----------- | :------------------------- |
|0.5.0    |  2024-06-06  | 首次发布                    |
|0.5.1    |  2024-06-06  | EventEngine模块中完成Event类的细节定义。|
|0.5.2    |  2024-06-06  | CalendarAgent模块变更为TimeAgent，并增加TimeEvent、TimeCore、TimeEngine和TimeAgent的细节定义。|
|0.5.3    |  2024-06-06  | 增加SystemMonitor模块，并做细节定义。|
|0.5.4    |  2024-06-06  | 增加对WebsiteAgent模块的初步定义，划分了http_utils和site子模块。http_utils用于共性工具的定义，site用于具体网站的适配。|
|0.5.5    |  2026-10-24  | 增加EventEngine的TaskMeta事件驱动任务基类定义。|
|0.5.6    |  2026-10-31  | Ubuntu 应用容器由 Supervisor 后台管理数据、事件和时间代理服务。|

## 架构描述

### 容器架构

#### Docker Images

|Docker|Image|Description|
|---|---|---|
|MySQL_image|mysql_image|MySQL 数据库服务器|
|Apache_image|apache_image|Apache Web 服务器|
|Ubuntu_image|ubuntu_image|Ubuntu 服务器|

#### Docker Containers

|Docker|Type|Network|Volume|IP|Description|
|---|---|---|---|---|---|
|Gateway||||172.18.0.1||
|MySQL Server||mysql_network|mysql_data|172.18.0.2||
|Apache Server||mysql_network|web_data|172.18.0.3||
|Ubuntu Server||mysql_network|src_space|172.18.0.5||
|Test Server||mysql_network|test_space|172.18.0.6||
|mysql_network|bridge|||172.18.0.0/16||
|mysql_data|volume||||/mnt/Milano/mysql_data|
|web_data|volume||||/mnt/Milano/web_data|
|src_space|volume||||/mnt/Milano/src_space|
|test_space|volume||||/mnt/Milano/test|

### App Server

* 容器名称: ubuntu_server_1
* IP: 172.18.0.5
* 进程管理器: Supervisor，由容器入口脚本以后台模式启动
* 托管服务: `data_service.py`、`event_service.py`、`time_agent_service.py`

<table>
  <tr>
    <th>Layer</th>
    <th>Module</th>
    <th>sub Module</th>
    <th>class</th>
    <th>Description</th>
  </tr>
  <tr>
    <td rowSpan="13">Base Layer</td>
    <td rowspan="5">EventEngine</td>
    <td>event</td>
    <td>Event</td>
    <td>描述Event对象的特性。</td>
  </tr>
  <tr>
    <td>event</td>
    <td>EventMeta</td>
    <td>EventMeta是包装在Event外部的信息，用于Redis传输。</td>
  </tr>
  <tr>
    <td>event</td>
    <td>EventFormatError</td>
    <td>事件格式异常类，描述信封格式非法的情况。</td>
  </tr>
  <tr>
    <td>event_bus</td>
    <td>RedisEventBus</td>
    <td>描述事件总线的行为</td>
  </tr>
  <tr>
    <td>task</td>
    <td>TaskMeta</td>
    <td>声明触发器、结果事件类型及进度；由 EventEngine 调用并发布返回结果。</td>
  </tr>
  <tr>
    <td>BasicUtils</td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td>ConfigModule</td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td rowspan="6">TimeAgent</td>
    <td>time_event</td>
    <td>TimeEvent</td>
    <td>基于Event对象派生出TimeEvent，描述时间事件的特性。</td>
  </tr>
  <tr>
    <td rowspan="3">time_agent</td>
    <td>TimeCore</td>
    <td>公共的计时核心类，用于驱动事件总线运行。</td>
  </tr>
  <tr>
    <td>TimeEngine</td>
    <td>基于不同时区的时间引擎，为了处理同一UCT时间下不同本地时间导致的时间差异。</td>
  </tr>
  <tr>
    <td>TimeAgent</td>
    <td>TimeAgent中集成TimeCore和TimeEngine，用于调度和处理不同的时间事件。</td>
  </tr>
  <tr>
    <td rowspan="2">calendar_agent</td>
    <td>CalendarAgent</td>
    <td>用于处理并产生日期级别的时间事件。</td>
  </tr>
  <tr>
    <td>TBD</td>
    <td>TBD</td>
  </tr>
  <tr>
    <td rowspan="11">Event Layer</td>
    <td>DataEvent</td>
    <td></td>
  </tr>
  <tr>
    <td rowSpan="3">DataEngine</td>
    <td>mysql_meta</td>
    <td>MySQLMeta</td>
    <td>定义最基础的数据库连接等行为</td>
  </tr>
  <tr>
    <td>mysql_table</td>
    <td>MySQLTable</td>
    <td>继承自MySQLMeta，定义数据表的增删改查操作</td>
  </tr>
  <tr>
    <td rowSpan="1">mysql_agent</td>
    <td>MySQLAgent</td>
    <td>集成多个MySQLTable，定义对MySQL数据库和数据表的具体操作。</td>
  </tr>
  <tr>
    <td rowspan="3">WebsiteAgent</td>
    <td>http_utils</td>
    <td>HttpClient</td>
    <td>定义网站相关的共性工具，如HTTP请求封装等。</td>
  </tr>
  <tr>
    <td rowSpan="2">website</td>
    <td>BaseSite</td>
    <td>定义站点适配器接口，以列表组合持有一个或多个HttpClient；网络操作由HttpClient提供。</td>
  </tr>
  <tr>
    <td>SiteSSE</td>
    <td>抓取上海证券交易所证券列表，并由WebsiteAgent发布结果事件。</td>
  </tr>
  <tr>
    <td>RiskMonitor</td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td>MonitorModule</td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td>BacktestModule</td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td>MarketModule</td>
    <td></td>
    <td></td>
  </tr>
</table>

### MySQL 数据库

|Database|User|IP|Password|
|---|---|---|---|
|All|root|localhost|No|
|website|www|172.18.0.3|No|
|stock_data|stock|172.18.0.5|No|
|test|stock|172.18.0.6|No|