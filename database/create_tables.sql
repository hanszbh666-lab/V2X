-- ============================================================
-- 智能交通云控平台 - 数据库表结构
-- ============================================================
-- 数据库: traffic_cloud_platform
-- 创建日期: 2026-01-06
-- 描述: 用于存储SUMO仿真的车辆轨迹和信号灯状态数据
-- ============================================================

-- 使用数据库
USE traffic_cloud_platform;

-- ============================================================
-- 表1: 车辆轨迹日志表 (vehicle_logs)
-- ============================================================
CREATE TABLE IF NOT EXISTS vehicle_logs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID，自增',
    sim_time DECIMAL(10, 2) NOT NULL COMMENT '仿真时间戳（秒）',
    veh_id VARCHAR(50) NOT NULL COMMENT '车辆ID',
    x DECIMAL(10, 2) NOT NULL COMMENT 'X坐标（米）',
    y DECIMAL(10, 2) NOT NULL COMMENT 'Y坐标（米）',
    speed DECIMAL(8, 2) NOT NULL COMMENT '速度（米/秒）',
    angle DECIMAL(6, 2) NOT NULL COMMENT '行驶角度（度）',
    lane_id VARCHAR(50) NOT NULL COMMENT '当前车道ID',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '数据入库时间',
    
    -- 索引优化
    INDEX idx_sim_time (sim_time) COMMENT '仿真时间索引',
    INDEX idx_veh_id (veh_id) COMMENT '车辆ID索引',
    INDEX idx_sim_time_veh (sim_time, veh_id) COMMENT '联合索引：时间+车辆',
    INDEX idx_created_at (created_at) COMMENT '入库时间索引'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='车辆轨迹日志表';

-- ============================================================
-- 表2: 信号灯状态日志表 (tls_logs)
-- ============================================================
CREATE TABLE IF NOT EXISTS tls_logs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID，自增',
    sim_time DECIMAL(10, 2) NOT NULL COMMENT '仿真时间戳（秒）',
    tls_id VARCHAR(50) NOT NULL COMMENT '信号灯ID',
    phase_index INT NOT NULL COMMENT '当前相位索引',
    state_string VARCHAR(255) NOT NULL COMMENT '信号灯状态字符串',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '数据入库时间',
    
    -- 索引优化
    INDEX idx_sim_time (sim_time) COMMENT '仿真时间索引',
    INDEX idx_tls_id (tls_id) COMMENT '信号灯ID索引',
    INDEX idx_sim_time_tls (sim_time, tls_id) COMMENT '联合索引：时间+信号灯',
    INDEX idx_created_at (created_at) COMMENT '入库时间索引'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='信号灯状态日志表';

-- ============================================================
-- 查看表结构
-- ============================================================
SHOW CREATE TABLE vehicle_logs;
SHOW CREATE TABLE tls_logs;

-- ============================================================
-- 表信息统计
-- ============================================================
SELECT 
    'vehicle_logs' AS table_name,
    COUNT(*) AS row_count
FROM vehicle_logs
UNION ALL
SELECT 
    'tls_logs' AS table_name,
    COUNT(*) AS row_count
FROM tls_logs;

-- ============================================================
-- 使用说明
-- ============================================================
-- 1. 导入此SQL文件：
--    mysql -u root -p < create_tables.sql
--    或在MySQL命令行中：SOURCE create_tables.sql;
--
-- 2. 验证表创建成功：
--    SHOW TABLES;
--    DESC vehicle_logs;
--    DESC tls_logs;
--
-- 3. 查询示例：
--    -- 查询某个时间段的车辆轨迹
--    SELECT * FROM vehicle_logs 
--    WHERE sim_time BETWEEN 100 AND 200 
--    ORDER BY sim_time, veh_id;
--
--    -- 查询信号灯状态变化
--    SELECT sim_time, phase_index, state_string 
--    FROM tls_logs 
--    WHERE tls_id = 'center' 
--    ORDER BY sim_time;
--
--    -- 统计每秒的车辆数量
--    SELECT FLOOR(sim_time) AS second, COUNT(DISTINCT veh_id) AS vehicle_count
--    FROM vehicle_logs
--    GROUP BY FLOOR(sim_time)
--    ORDER BY second;
--
-- 4. 数据清理（谨慎使用）：
--    TRUNCATE TABLE vehicle_logs;
--    TRUNCATE TABLE tls_logs;
-- ============================================================
