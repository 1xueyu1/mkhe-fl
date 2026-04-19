package main

import (
	"io/ioutil"
	"os"
	"testing"
)

func TestExperimentTrackerLifecycle(t *testing.T) {
	dir, err := ioutil.TempDir("", "mkhe-exp-")
	if err != nil {
		t.Fatalf("创建临时目录失败: %v", err)
	}
	defer os.RemoveAll(dir)

	tracker, err := NewExperimentTracker(dir)
	if err != nil {
		t.Fatalf("创建 tracker 失败: %v", err)
	}

	startResp, err := tracker.Start(ExperimentStartRequest{
		Name:      "lifecycle-test",
		SetActive: true,
	})
	if err != nil {
		t.Fatalf("启动实验失败: %v", err)
	}
	if startResp.ExperimentID == "" {
		t.Fatal("experiment_id 不能为空")
	}

	experimentID := startResp.ExperimentID

	err = tracker.RecordEvent(experimentID, ExperimentEvent{
		Round:             1,
		Operation:         "encrypt",
		Status:            "success",
		DurationMS:        12.5,
		OutputCipherCount: 2,
		WeightCount:       128,
	})
	if err != nil {
		t.Fatalf("记录事件失败: %v", err)
	}

	err = tracker.RecordEvent(experimentID, ExperimentEvent{
		Round:      1,
		Operation:  "aggregate",
		Status:     "failed",
		DurationMS: 8.3,
		Error:      "mock error",
	})
	if err != nil {
		t.Fatalf("记录失败事件失败: %v", err)
	}

	summary, err := tracker.Summary(experimentID)
	if err != nil {
		t.Fatalf("读取 summary 失败: %v", err)
	}
	if summary.TotalEvents != 2 {
		t.Fatalf("summary total events 异常: %d", summary.TotalEvents)
	}
	if summary.SuccessEvents != 1 || summary.FailureEvents != 1 {
		t.Fatalf("success/failure 统计异常: success=%d failure=%d", summary.SuccessEvents, summary.FailureEvents)
	}

	events, total, err := tracker.GetEvents(experimentID, 100)
	if err != nil {
		t.Fatalf("读取事件失败: %v", err)
	}
	if total != 2 || len(events) != 2 {
		t.Fatalf("events 数量异常: total=%d len=%d", total, len(events))
	}

	csvPath, err := tracker.ExportEventsCSV(experimentID)
	if err != nil {
		t.Fatalf("导出 CSV 失败: %v", err)
	}
	if _, err := os.Stat(csvPath); err != nil {
		t.Fatalf("CSV 文件不存在: %v", err)
	}

	plotData, err := tracker.BuildPlotData(experimentID)
	if err != nil {
		t.Fatalf("构建 plot-data 失败: %v", err)
	}
	if len(plotData.LatencyByOperation) == 0 {
		t.Fatalf("plot-data 为空: %+v", plotData)
	}

	stopResp, err := tracker.Stop(experimentID)
	if err != nil {
		t.Fatalf("停止实验失败: %v", err)
	}
	if stopResp.TotalEvents != 2 {
		t.Fatalf("停止时统计异常: %d", stopResp.TotalEvents)
	}
}

func TestExperimentTrackerReload(t *testing.T) {
	dir, err := ioutil.TempDir("", "mkhe-exp-reload-")
	if err != nil {
		t.Fatalf("创建临时目录失败: %v", err)
	}
	defer os.RemoveAll(dir)

	tracker, err := NewExperimentTracker(dir)
	if err != nil {
		t.Fatalf("创建 tracker 失败: %v", err)
	}

	startResp, err := tracker.Start(ExperimentStartRequest{Name: "reload-test", SetActive: true})
	if err != nil {
		t.Fatalf("启动实验失败: %v", err)
	}

	experimentID := startResp.ExperimentID
	err = tracker.RecordEvent(experimentID, ExperimentEvent{Operation: "decrypt", Status: "success", DurationMS: 3.1})
	if err != nil {
		t.Fatalf("记录事件失败: %v", err)
	}

	reloaded, err := NewExperimentTracker(dir)
	if err != nil {
		t.Fatalf("重载 tracker 失败: %v", err)
	}

	summary, err := reloaded.Summary(experimentID)
	if err != nil {
		t.Fatalf("重载后读取 summary 失败: %v", err)
	}
	if summary.TotalEvents != 1 {
		t.Fatalf("重载后事件数量异常: %d", summary.TotalEvents)
	}
}

func TestBuildStrategyComparison(t *testing.T) {
	dir, err := ioutil.TempDir("", "mkhe-exp-strategy-")
	if err != nil {
		t.Fatalf("创建临时目录失败: %v", err)
	}
	defer os.RemoveAll(dir)

	tracker, err := NewExperimentTracker(dir)
	if err != nil {
		t.Fatalf("创建 tracker 失败: %v", err)
	}

	waRun, err := tracker.Start(ExperimentStartRequest{
		Name:      "wa-mnist",
		SetActive: true,
		Tags: map[string]string{
			"strategy": "weighted_average",
			"dataset":  "mnist",
		},
	})
	if err != nil {
		t.Fatalf("启动 weighted_average 实验失败: %v", err)
	}

	momRun, err := tracker.Start(ExperimentStartRequest{
		Name:      "mom-mnist",
		SetActive: false,
		Tags: map[string]string{
			"strategy": "momentum",
			"dataset":  "mnist",
		},
	})
	if err != nil {
		t.Fatalf("启动 momentum 实验失败: %v", err)
	}

	err = tracker.RecordEvent(waRun.ExperimentID, ExperimentEvent{
		Round:     1,
		Operation: "round_secure_aggregate",
		Status:    "success",
		Metrics: map[string]float64{
			"accuracy":                   0.82,
			"aggregate_ms":               40,
			"decrypt_ms":                 20,
			"encrypted_compute_ms":       60,
			"estimated_cipher_ref_bytes": 1024,
			"input_cipher_count":         10,
			"output_cipher_count":        2,
		},
	})
	if err != nil {
		t.Fatalf("记录 weighted_average 事件失败: %v", err)
	}

	err = tracker.RecordEvent(momRun.ExperimentID, ExperimentEvent{
		Round:     1,
		Operation: "round_secure_aggregate",
		Status:    "success",
		Metrics: map[string]float64{
			"accuracy":                   0.86,
			"aggregate_ms":               48,
			"decrypt_ms":                 22,
			"server_update_ms":           3,
			"encrypted_compute_ms":       70,
			"estimated_cipher_ref_bytes": 1200,
			"input_cipher_count":         10,
			"output_cipher_count":        2,
		},
	})
	if err != nil {
		t.Fatalf("记录 momentum 事件失败: %v", err)
	}

	compare, err := tracker.BuildStrategyComparison(nil)
	if err != nil {
		t.Fatalf("BuildStrategyComparison 失败: %v", err)
	}

	if compare.ExperimentCount != 2 {
		t.Fatalf("实验数异常: %d", compare.ExperimentCount)
	}
	if compare.StrategyCount != 2 {
		t.Fatalf("策略数异常: %d", compare.StrategyCount)
	}

	byStrategy := make(map[string]StrategyComparisonItem)
	for _, item := range compare.Items {
		byStrategy[item.Strategy] = item
	}

	wa, ok := byStrategy[AggregationMethodWeightedAverage]
	if !ok {
		t.Fatalf("未找到 weighted_average 汇总")
	}
	if wa.AccuracyCount != 1 || wa.AvgAccuracy < 0.819 || wa.AvgAccuracy > 0.821 {
		t.Fatalf("weighted_average accuracy 统计异常: %+v", wa)
	}
	if wa.AvgEncryptedComputeMS != 60 {
		t.Fatalf("weighted_average encrypted_compute_ms 异常: %.2f", wa.AvgEncryptedComputeMS)
	}

	momentum, ok := byStrategy[AggregationMethodMomentum]
	if !ok {
		t.Fatalf("未找到 momentum 汇总")
	}
	if momentum.AccuracyCount != 1 || momentum.AvgAccuracy < 0.859 || momentum.AvgAccuracy > 0.861 {
		t.Fatalf("momentum accuracy 统计异常: %+v", momentum)
	}
	if momentum.AvgServerUpdateMS != 3 {
		t.Fatalf("momentum server_update_ms 异常: %.2f", momentum.AvgServerUpdateMS)
	}
}
