package main

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"math"
	"strings"
	"sync"

	"mk-lattigo/mkckks"
	"mk-lattigo/mkrlwe"

	"github.com/ldsec/lattigo/v2/ckks"
	"github.com/ldsec/lattigo/v2/ring"
	"github.com/ldsec/lattigo/v2/rlwe"
	"github.com/ldsec/lattigo/v2/utils"
)

// ================================================================
//  CKKS 参数预设
// ================================================================

var (
	paramPN15QP880 = ckks.ParametersLiteral{
		LogN:     15,
		LogSlots: 14,
		Q: []uint64{
			0xfffffffff6a0001,
			0x3fffffffd60001, 0x3fffffffca0001,
			0x3fffffff6d0001, 0x3fffffff5d0001,
			0x3fffffff550001, 0x3fffffff390001,
			0x3fffffff360001, 0x3fffffff2a0001,
			0x3fffffff000001, 0x3ffffffefa0001,
			0x3ffffffef40001, 0x3ffffffed70001,
			0x3ffffffed30001,
		},
		P:     []uint64{0x7ffffffffe70001, 0x7ffffffffe10001},
		Scale: 1 << 54,
		Sigma: rlwe.DefaultSigma,
	}
	paramPN14QP439 = ckks.ParametersLiteral{
		LogN:     14,
		LogSlots: 13,
		Q: []uint64{
			0x7ffffffffe70001,
			0xffffffff00001, 0xfffffffe40001,
			0xfffffffe20001, 0xfffffffbe0001,
			0xfffffffa60001,
		},
		P:     []uint64{0xffffffffffc0001, 0xfffffffff840001},
		Scale: 1 << 52,
		Sigma: rlwe.DefaultSigma,
	}
)

type InitTuningOptions struct {
	ParamProfile string
	QLevels      int
	ScaleBits    int
	SecurityBits int
}

func cloneU64Slice(src []uint64) []uint64 {
	if len(src) == 0 {
		return nil
	}
	dst := make([]uint64, len(src))
	copy(dst, src)
	return dst
}

func cloneParamLiteral(src ckks.ParametersLiteral) ckks.ParametersLiteral {
	dst := src
	dst.Q = cloneU64Slice(src.Q)
	dst.P = cloneU64Slice(src.P)
	return dst
}

func normalizeAverageDomain(raw string) string {
	v := strings.TrimSpace(strings.ToLower(raw))
	if v == "plaintext" {
		return "plaintext"
	}
	return "ciphertext"
}

func deriveScaleBits(scale float64) int {
	if scale <= 0 {
		return 0
	}
	return int(math.Round(math.Log2(scale)))
}

func resolveParamLiteral(logN int, options InitTuningOptions) (ckks.ParametersLiteral, string, error) {
	if options.SecurityBits > 0 && options.SecurityBits < 128 {
		return ckks.ParametersLiteral{}, "", fmt.Errorf("security_bits=%d 不受支持，当前仅支持 >=128", options.SecurityBits)
	}

	profile := strings.TrimSpace(strings.ToLower(options.ParamProfile))
	if profile == "" {
		profile = "compat439"
	}

	var paramLit ckks.ParametersLiteral
	resolvedProfile := profile

	switch logN {
	case 15:
		switch profile {
		case "default", "default880", "compat880", "compat439":
			resolvedProfile = "default880"
			paramLit = cloneParamLiteral(paramPN15QP880)
		case "compact":
			resolvedProfile = "compact"
			paramLit = cloneParamLiteral(paramPN15QP880)
			if options.QLevels <= 0 {
				options.QLevels = 12
			}
			if options.ScaleBits <= 0 {
				options.ScaleBits = 52
			}
		default:
			return ckks.ParametersLiteral{}, "", fmt.Errorf("logN=15 不支持 param_profile=%q", options.ParamProfile)
		}
	default:
		// 兼容旧逻辑：未显式指定时默认 LogN=14 + PN14QP439
		switch profile {
		case "compat439", "default", "":
			resolvedProfile = "compat439"
			paramLit = cloneParamLiteral(paramPN14QP439)
		case "default438":
			resolvedProfile = "default438"
			paramLit = cloneParamLiteral(ckks.PN14QP438)
		case "compact":
			resolvedProfile = "compact"
			paramLit = cloneParamLiteral(paramPN14QP439)
			if options.QLevels <= 0 {
				options.QLevels = 5
			}
			if options.ScaleBits <= 0 {
				options.ScaleBits = 50
			}
		default:
			return ckks.ParametersLiteral{}, "", fmt.Errorf("logN=14 不支持 param_profile=%q", options.ParamProfile)
		}
	}

	if options.QLevels > 0 {
		if options.QLevels < 2 {
			return ckks.ParametersLiteral{}, "", fmt.Errorf("q_levels 过小: %d (至少为 2)", options.QLevels)
		}
		if options.QLevels > len(paramLit.Q) {
			return ckks.ParametersLiteral{}, "", fmt.Errorf("q_levels=%d 超出上限 %d", options.QLevels, len(paramLit.Q))
		}
		paramLit.Q = cloneU64Slice(paramLit.Q[:options.QLevels])
	}

	if options.ScaleBits > 0 {
		if options.ScaleBits < 30 || options.ScaleBits > 60 {
			return ckks.ParametersLiteral{}, "", fmt.Errorf("scale_bits=%d 超出建议范围 [30,60]", options.ScaleBits)
		}
		paramLit.Scale = math.Exp2(float64(options.ScaleBits))
	}

	return paramLit, resolvedProfile, nil
}

// ================================================================
//  密文存储条目
// ================================================================

// CipherEntry 在内存中保存密文及其元数据
type CipherEntry struct {
	Ciphertext *mkckks.Ciphertext
	ClientID   string
	Round      int
	LayerTag   string
	ChunkIndex int
}

// CipherAggregationState 保存密文域策略状态（不暴露明文）
type CipherAggregationState struct {
	AccumCipherIDs    []string
	VelocityCipherIDs []string
	AccumSteps        int
}

type ServerEvalBestState struct {
	BestAccuracy   float64
	BestRound      int
	CheckpointPath string
	Initialized    bool
}

// ================================================================
//  HEService — 核心服务
// ================================================================

type HEService struct {
	mu sync.RWMutex

	// HE 基础组件
	Params    mkckks.Parameters
	RingQ     *ring.Ring
	PRNG      utils.PRNG
	Kgen      *mkrlwe.KeyGenerator
	SkSet     *mkrlwe.SecretKeySet
	PkSet     *mkrlwe.PublicKeySet
	RlkSet    *mkrlwe.RelinearizationKeySet
	RtkSet    *mkrlwe.RotationKeySet
	Encryptor *mkckks.Encryptor
	Decryptor *mkckks.Decryptor
	Evaluator *mkckks.Evaluator
	IdSet     *mkrlwe.IDSet

	// 联邦学习状态
	Initialized    bool
	CurrentRound   int
	CipherStore    map[string]*CipherEntry
	ClientList     []string
	CipherStrategy map[string]*CipherAggregationState
	ServerEvalBest map[string]*ServerEvalBestState
}

// NewHEService 创建空的 HE 服务实例
func NewHEService() *HEService {
	return &HEService{
		CipherStore:    make(map[string]*CipherEntry),
		CurrentRound:   1,
		CipherStrategy: make(map[string]*CipherAggregationState),
		ServerEvalBest: make(map[string]*ServerEvalBestState),
	}
}

// generateID 生成 32 字符十六进制随机 ID
func generateID() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

// ================================================================
//  系统初始化
// ================================================================

// Init 初始化 MKHE 加密环境（兼容旧签名）
func (s *HEService) Init(logN int, clientIDs []string) (*InitResponse, error) {
	return s.InitWithOptions(logN, clientIDs, InitTuningOptions{})
}

// InitWithOptions 初始化 MKHE 加密环境，支持参数与性能调优选项。
func (s *HEService) InitWithOptions(logN int, clientIDs []string, options InitTuningOptions) (*InitResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	paramLit, resolvedProfile, err := resolveParamLiteral(logN, options)
	if err != nil {
		return nil, err
	}

	ckksParams, err := ckks.NewParametersFromLiteral(paramLit)
	if err != nil {
		return nil, fmt.Errorf("创建 CKKS 参数失败: %w", err)
	}

	params := mkckks.NewParameters(ckksParams)
	s.Params = params
	s.IdSet = mkrlwe.NewIDSet()
	s.Kgen = mkckks.NewKeyGenerator(params)
	s.SkSet = mkrlwe.NewSecretKeySet()
	s.PkSet = mkrlwe.NewPublicKeyKeySet()
	s.RlkSet = mkrlwe.NewRelinearizationKeyKeySet(params.Parameters)
	s.RtkSet = mkrlwe.NewRotationKeySet()
	s.Encryptor = mkckks.NewEncryptor(params)
	s.Decryptor = mkckks.NewDecryptor(params)
	s.Evaluator = mkckks.NewEvaluator(params)
	s.RingQ = params.RingQ()
	s.PRNG, _ = utils.NewPRNG()

	// 注册初始参与方
	for _, id := range clientIDs {
		s.registerClientUnsafe(id)
	}

	s.Initialized = true
	s.CurrentRound = 1
	s.CipherStore = make(map[string]*CipherEntry)
	s.ClientList = append([]string{}, clientIDs...)
	s.CipherStrategy = make(map[string]*CipherAggregationState)
	s.ServerEvalBest = make(map[string]*ServerEvalBestState)

	securityBits := options.SecurityBits
	if securityBits <= 0 {
		securityBits = 128
	}

	return &InitResponse{
		Status:          "initialized",
		Slots:           params.Slots(),
		MaxLevel:        params.MaxLevel(),
		Scale:           params.Scale(),
		LogN:            params.LogN(),
		QLevels:         len(paramLit.Q),
		ScaleBits:       deriveScaleBits(paramLit.Scale),
		ParamProfile:    resolvedProfile,
		SecurityBits:    securityBits,
		RegisteredCount: len(clientIDs),
	}, nil
}

// registerClientUnsafe 注册客户端（无锁，内部调用）
func (s *HEService) registerClientUnsafe(id string) {
	s.IdSet.Add(id)
	sk, pk := s.Kgen.GenKeyPair(id)
	r := s.Kgen.GenSecretKey(id)
	rlk := s.Kgen.GenRelinearizationKey(sk, r)
	s.SkSet.AddSecretKey(sk)
	s.PkSet.AddPublicKey(pk)
	s.RlkSet.AddRelinearizationKey(rlk)
}

// ================================================================
//  客户端注册
// ================================================================

// RegisterClient 动态注册一个新的 FL 客户端
func (s *HEService) RegisterClient(clientID string) (*RegisterClientResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	for _, id := range s.ClientList {
		if id == clientID {
			return nil, fmt.Errorf("客户端 %s 已注册", clientID)
		}
	}

	s.registerClientUnsafe(clientID)
	s.ClientList = append(s.ClientList, clientID)

	return &RegisterClientResponse{
		ClientID:     clientID,
		HasPublicKey: true,
		HasSecretKey: true,
	}, nil
}

// ================================================================
//  模型加密（自动分 chunk）
// ================================================================

// EncryptModel 对客户端的明文权重进行 MKHE 加密
// 当权重数量超过 slots 时自动拆分为多个密文
func (s *HEService) EncryptModel(clientID string, weights []float64, round int, layerTag string) (*EncryptModelResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	pk, hasPk := s.PkSet.Value[clientID]
	if !hasPk {
		return nil, fmt.Errorf("未找到客户端 %s 的公钥", clientID)
	}

	slots := s.Params.Slots()
	chunkCount := int(math.Ceil(float64(len(weights)) / float64(slots)))
	if chunkCount == 0 {
		chunkCount = 1
	}

	cipherIDs := make([]string, chunkCount)

	for i := 0; i < chunkCount; i++ {
		start := i * slots
		end := start + slots
		if end > len(weights) {
			end = len(weights)
		}

		// 将 float64 转为 complex128（虚部为 0）
		values := make([]complex128, slots)
		for j := 0; j < end-start; j++ {
			values[j] = complex(weights[start+j], 0)
		}

		msg := mkckks.NewMessage(s.Params)
		copy(msg.Value, values)
		ct := s.Encryptor.EncryptMsgNew(msg, pk)

		cid := generateID()
		s.CipherStore[cid] = &CipherEntry{
			Ciphertext: ct,
			ClientID:   clientID,
			Round:      round,
			LayerTag:   layerTag,
			ChunkIndex: i,
		}
		cipherIDs[i] = cid
	}

	return &EncryptModelResponse{
		CipherIDs:  cipherIDs,
		ChunkCount: chunkCount,
		Round:      round,
	}, nil
}

// ================================================================
//  同态聚合
// ================================================================

// Aggregate 对多个客户端的密文执行同态加法聚合
// cipherGroups[i] = 第 i 个 chunk 来自各参与方的密文 ID
func (s *HEService) Aggregate(cipherGroups [][]string, round int, average bool, clientCount int, averageDomain string, pruneInputs bool) (*AggregateResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	avgDomain := normalizeAverageDomain(averageDomain)
	deferredDivideBy := 0.0

	resultIDs := make([]string, len(cipherGroups))

	for gi, group := range cipherGroups {
		if len(group) == 0 {
			return nil, fmt.Errorf("第 %d 组密文列表为空", gi)
		}

		first, ok := s.CipherStore[group[0]]
		if !ok {
			return nil, fmt.Errorf("密文 %s 不存在", group[0])
		}

		result := first.Ciphertext.CopyNew()

		// 逐一同态相加
		for _, cid := range group[1:] {
			entry, ok := s.CipherStore[cid]
			if !ok {
				return nil, fmt.Errorf("密文 %s 不存在", cid)
			}
			result = s.Evaluator.AddNew(result, entry.Ciphertext)
		}

		// 可选: 乘以 1/N 求均值（消耗一层 level）
		if average && clientCount > 1 {
			if avgDomain == "plaintext" {
				deferredDivideBy = float64(clientCount)
			} else {
				scaleFactor := 1.0 / float64(clientCount)
				s.Evaluator.MultByConst(result, scaleFactor, result)
				if err := s.Evaluator.Rescale(result, s.Params.Scale(), result); err != nil {
					return nil, fmt.Errorf("rescale 失败: %w", err)
				}
			}
		}

		rid := generateID()
		s.CipherStore[rid] = &CipherEntry{
			Ciphertext: result,
			ClientID:   "aggregated",
			Round:      round,
			LayerTag:   first.LayerTag,
			ChunkIndex: first.ChunkIndex,
		}
		resultIDs[gi] = rid

		if pruneInputs {
			for _, cid := range group {
				delete(s.CipherStore, cid)
			}
		}
	}

	return &AggregateResponse{
		AggregatedCipherIDs: resultIDs,
		Round:               round,
		AverageDomain:       avgDomain,
		DeferredDivideBy:    deferredDivideBy,
	}, nil
}

func (s *HEService) ensureCipherStrategyStateUnsafe(stateKey string, chunkCount int, reset bool) *CipherAggregationState {
	if reset {
		delete(s.CipherStrategy, stateKey)
	}
	state, ok := s.CipherStrategy[stateKey]
	if !ok {
		state = &CipherAggregationState{}
		s.CipherStrategy[stateKey] = state
	}
	if len(state.AccumCipherIDs) != chunkCount {
		state.AccumCipherIDs = make([]string, chunkCount)
		state.AccumSteps = 0
	}
	if len(state.VelocityCipherIDs) != chunkCount {
		state.VelocityCipherIDs = make([]string, chunkCount)
	}
	return state
}

func normalizeAggregationMethod(method string) string {
	m := strings.TrimSpace(strings.ToLower(method))
	switch m {
	case "", "weighted", "weighted_avg", "weightedaverage", "fedavg":
		return AggregationMethodWeightedAverage
	case "gradientaccumulation", "gradient_accum", "gradient-accumulation":
		return AggregationMethodGradientAccum
	case "momentum", "adaptive", "adaptive_aggregation", "adaptive-aggregation":
		return AggregationMethodMomentum
	default:
		return m
	}
}

func (s *HEService) loadCipherEntriesUnsafe(cipherIDs []string) ([]*CipherEntry, error) {
	entries := make([]*CipherEntry, len(cipherIDs))
	for i, cid := range cipherIDs {
		entry, ok := s.CipherStore[cid]
		if !ok {
			return nil, fmt.Errorf("密文 %s 不存在", cid)
		}
		entries[i] = entry
	}
	return entries, nil
}

func (s *HEService) storeDerivedCipherUnsafe(ct *mkckks.Ciphertext, base *CipherEntry, clientID string, round int, layerTag string) string {
	cid := generateID()
	resolvedLayer := layerTag
	if strings.TrimSpace(resolvedLayer) == "" && base != nil {
		resolvedLayer = base.LayerTag
	}
	s.CipherStore[cid] = &CipherEntry{
		Ciphertext: ct,
		ClientID:   clientID,
		Round:      round,
		LayerTag:   resolvedLayer,
		ChunkIndex: base.ChunkIndex,
	}
	return cid
}

func (s *HEService) multByConstAndRescaleUnsafe(src *mkckks.Ciphertext, scalar float64) (*mkckks.Ciphertext, error) {
	if scalar == 1.0 {
		return src.CopyNew(), nil
	}
	out := src.CopyNew()
	s.Evaluator.MultByConst(out, scalar, out)
	if err := s.Evaluator.Rescale(out, s.Params.Scale(), out); err != nil {
		return nil, fmt.Errorf("rescale 失败: %w", err)
	}
	return out, nil
}

func resolveEvaluateStateKey(stateKey, dataset, strategy string) string {
	if k := strings.TrimSpace(stateKey); k != "" {
		return strings.ToLower(k)
	}

	dataset = strings.ToLower(strings.TrimSpace(dataset))
	strategy = strings.ToLower(strings.TrimSpace(strategy))

	if dataset == "" && strategy == "" {
		return DefaultAggregationStateKey
	}
	if dataset == "" {
		return strategy
	}
	if strategy == "" {
		return dataset
	}
	return dataset + "|" + strategy
}

// ApplyCipherAggregationStrategy 在密文域执行策略聚合。
func (s *HEService) ApplyCipherAggregationStrategy(req CipherStrategyRequest) (*CipherStrategyResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}
	if len(req.CurrentCipherIDs) == 0 || len(req.AveragedCipherIDs) == 0 {
		return nil, fmt.Errorf("current_cipher_ids 和 averaged_cipher_ids 不能为空")
	}
	if len(req.CurrentCipherIDs) != len(req.AveragedCipherIDs) {
		return nil, fmt.Errorf("current_cipher_ids 与 averaged_cipher_ids 长度不一致")
	}

	method := normalizeAggregationMethod(req.Method)
	stateKey := strings.TrimSpace(req.StateKey)
	if stateKey == "" {
		stateKey = DefaultAggregationStateKey
	}

	serverLR := req.ServerLR
	if serverLR == 0 {
		serverLR = defaultAggregationServerLR
	}
	if serverLR < 0 {
		return nil, fmt.Errorf("server_lr 不能为负数")
	}

	momentumBeta := req.MomentumBeta
	if momentumBeta == 0 {
		momentumBeta = defaultAggregationBeta
	}
	if momentumBeta < 0 || momentumBeta >= 1 {
		return nil, fmt.Errorf("momentum_beta 需满足 [0,1)")
	}

	accumSteps := req.AccumSteps
	if accumSteps <= 0 {
		accumSteps = defaultAggregationAccumStep
	}

	currentEntries, err := s.loadCipherEntriesUnsafe(req.CurrentCipherIDs)
	if err != nil {
		return nil, err
	}
	averagedEntries, err := s.loadCipherEntriesUnsafe(req.AveragedCipherIDs)
	if err != nil {
		return nil, err
	}

	chunkCount := len(currentEntries)
	state := s.ensureCipherStrategyStateUnsafe(stateKey, chunkCount, req.ResetState)

	updatedIDs := make([]string, chunkCount)
	applied := true

	switch method {
	case AggregationMethodWeightedAverage:
		for i := 0; i < chunkCount; i++ {
			updatedIDs[i] = s.storeDerivedCipherUnsafe(
				averagedEntries[i].Ciphertext.CopyNew(),
				averagedEntries[i],
				"strategy_"+method,
				req.Round,
				req.LayerTag,
			)
		}

	case AggregationMethodGradientAccum:
		for i := 0; i < chunkCount; i++ {
			delta := s.Evaluator.SubNew(averagedEntries[i].Ciphertext, currentEntries[i].Ciphertext)
			accCT := delta

			if prevID := strings.TrimSpace(state.AccumCipherIDs[i]); prevID != "" {
				if prevEntry, ok := s.CipherStore[prevID]; ok {
					accCT = s.Evaluator.AddNew(prevEntry.Ciphertext, delta)
				}
			}

			state.AccumCipherIDs[i] = s.storeDerivedCipherUnsafe(
				accCT,
				averagedEntries[i],
				"strategy_buffer_"+method,
				req.Round,
				req.LayerTag,
			)
		}

		state.AccumSteps++
		if state.AccumSteps >= accumSteps {
			for i := 0; i < chunkCount; i++ {
				accEntry, ok := s.CipherStore[state.AccumCipherIDs[i]]
				if !ok {
					return nil, fmt.Errorf("累加缓冲密文不存在: %s", state.AccumCipherIDs[i])
				}

				stepUpdate, err := s.multByConstAndRescaleUnsafe(accEntry.Ciphertext, serverLR)
				if err != nil {
					return nil, err
				}
				updated := s.Evaluator.AddNew(currentEntries[i].Ciphertext, stepUpdate)
				updatedIDs[i] = s.storeDerivedCipherUnsafe(
					updated,
					currentEntries[i],
					"strategy_"+method,
					req.Round,
					req.LayerTag,
				)
			}
			state.AccumCipherIDs = make([]string, chunkCount)
			state.AccumSteps = 0
		} else {
			applied = false
			for i := 0; i < chunkCount; i++ {
				updatedIDs[i] = s.storeDerivedCipherUnsafe(
					currentEntries[i].Ciphertext.CopyNew(),
					currentEntries[i],
					"strategy_hold_"+method,
					req.Round,
					req.LayerTag,
				)
			}
		}

	case AggregationMethodMomentum:
		newVelocityIDs := make([]string, chunkCount)
		for i := 0; i < chunkCount; i++ {
			delta := s.Evaluator.SubNew(averagedEntries[i].Ciphertext, currentEntries[i].Ciphertext)

			velocity := delta
			if prevID := strings.TrimSpace(state.VelocityCipherIDs[i]); prevID != "" {
				if prevEntry, ok := s.CipherStore[prevID]; ok {
					scaledVel, err := s.multByConstAndRescaleUnsafe(prevEntry.Ciphertext, momentumBeta)
					if err != nil {
						return nil, err
					}
					velocity = s.Evaluator.AddNew(scaledVel, delta)
				}
			}

			newVelocityIDs[i] = s.storeDerivedCipherUnsafe(
				velocity,
				averagedEntries[i],
				"strategy_velocity_"+method,
				req.Round,
				req.LayerTag,
			)

			stepUpdate, err := s.multByConstAndRescaleUnsafe(velocity, serverLR)
			if err != nil {
				return nil, err
			}
			updated := s.Evaluator.AddNew(currentEntries[i].Ciphertext, stepUpdate)
			updatedIDs[i] = s.storeDerivedCipherUnsafe(
				updated,
				currentEntries[i],
				"strategy_"+method,
				req.Round,
				req.LayerTag,
			)
		}
		state.VelocityCipherIDs = newVelocityIDs

	default:
		return nil, fmt.Errorf("不支持的聚合策略: %s", method)
	}

	return &CipherStrategyResponse{
		Method:           method,
		Round:            req.Round,
		StateKey:         stateKey,
		Applied:          applied,
		UpdatedCipherIDs: updatedIDs,
		BufferedSteps:    state.AccumSteps,
		ServerLR:         serverLR,
		MomentumBeta:     momentumBeta,
		AccumSteps:       accumSteps,
	}, nil
}

// AggregateFederatedEvaluate 对客户端 evaluate 指标执行加权聚合
func (s *HEService) AggregateFederatedEvaluate(req FederatedEvaluateRequest) (*FederatedEvaluateResponse, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}
	if len(req.Metrics) == 0 {
		return nil, fmt.Errorf("metrics 不能为空")
	}

	totalExamples := 0
	weightedAccuracy := 0.0
	weightedLoss := 0.0
	validClientCount := 0

	accValues := make([]float64, 0, len(req.Metrics))
	minAcc := 0.0
	maxAcc := 0.0

	for _, metric := range req.Metrics {
		if metric.NumExamples <= 0 {
			continue
		}
		if validClientCount == 0 {
			minAcc = metric.Accuracy
			maxAcc = metric.Accuracy
		} else {
			if metric.Accuracy < minAcc {
				minAcc = metric.Accuracy
			}
			if metric.Accuracy > maxAcc {
				maxAcc = metric.Accuracy
			}
		}

		validClientCount++
		totalExamples += metric.NumExamples
		weightedAccuracy += metric.Accuracy * float64(metric.NumExamples)
		weightedLoss += metric.TestLoss * float64(metric.NumExamples)
		accValues = append(accValues, metric.Accuracy)
	}

	if validClientCount == 0 || totalExamples == 0 {
		return nil, fmt.Errorf("metrics 中没有有效的 num_examples")
	}

	meanAcc := weightedAccuracy / float64(totalExamples)
	stdAcc := 0.0
	if len(accValues) > 1 {
		sum := 0.0
		for _, v := range accValues {
			d := v - meanAcc
			sum += d * d
		}
		stdAcc = math.Sqrt(sum / float64(len(accValues)))
	}

	return &FederatedEvaluateResponse{
		Round:         req.Round,
		StateKey:      resolveEvaluateStateKey(req.StateKey, req.Dataset, req.Strategy),
		ClientCount:   validClientCount,
		TotalExamples: totalExamples,
		Accuracy:      meanAcc,
		TestLoss:      weightedLoss / float64(totalExamples),
		MinClientAcc:  minAcc,
		MaxClientAcc:  maxAcc,
		StdClientAcc:  stdAcc,
	}, nil
}

// RecordServerEvaluate 记录服务端中心评估并维护最优精度
func (s *HEService) RecordServerEvaluate(req ServerEvaluateRequest) (*ServerEvaluateResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	stateKey := resolveEvaluateStateKey(req.StateKey, req.Dataset, req.Strategy)
	best, ok := s.ServerEvalBest[stateKey]
	if !ok {
		best = &ServerEvalBestState{}
		s.ServerEvalBest[stateKey] = best
	}
	hadBest := best.Initialized

	resp := &ServerEvaluateResponse{
		Round:    req.Round,
		StateKey: stateKey,
		Accuracy: req.Accuracy,
		Loss:     req.Loss,
	}

	if !best.Initialized || req.Accuracy > best.BestAccuracy {
		prevBest := best.BestAccuracy
		best.BestAccuracy = req.Accuracy
		best.BestRound = req.Round
		best.Initialized = true
		if strings.TrimSpace(req.CheckpointPath) != "" {
			best.CheckpointPath = strings.TrimSpace(req.CheckpointPath)
		}
		resp.IsBest = true
		if !hadBest {
			resp.Improvement = req.Accuracy
		} else {
			resp.Improvement = req.Accuracy - prevBest
		}
	} else {
		resp.IsBest = false
		resp.Improvement = req.Accuracy - best.BestAccuracy
	}

	resp.BestAccuracy = best.BestAccuracy
	resp.BestRound = best.BestRound
	resp.CheckpointPath = best.CheckpointPath

	return resp, nil
}

// ================================================================
//  集中式解密（需全部密钥）
// ================================================================

// Decrypt 使用所有参与方的密钥集合完整解密
func (s *HEService) Decrypt(cipherIDs []string, weightCount int, divideBy float64) (*DecryptResponse, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	var allWeights []float64

	for _, cid := range cipherIDs {
		entry, ok := s.CipherStore[cid]
		if !ok {
			return nil, fmt.Errorf("密文 %s 不存在", cid)
		}
		msg := s.Decryptor.Decrypt(entry.Ciphertext, s.SkSet)
		for _, v := range msg.Value {
			allWeights = append(allWeights, real(v))
		}
	}

	// 截断到原始权重长度（去除 slot 填充的零）
	if weightCount > 0 && weightCount < len(allWeights) {
		allWeights = allWeights[:weightCount]
	}
	if divideBy < 0 {
		return nil, fmt.Errorf("divide_by 不能为负数")
	}
	if divideBy > 0 && divideBy != 1.0 {
		for i := range allWeights {
			allWeights[i] /= divideBy
		}
	}

	return &DecryptResponse{
		Weights: allWeights,
		Length:  len(allWeights),
	}, nil
}

// ================================================================
//  分布式部分解密（安全协议）
// ================================================================

// PartialDecrypt 使用指定客户端的密钥执行部分解密
// 返回部分解密后的新密文 ID（原密文不变）
func (s *HEService) PartialDecrypt(cipherIDs []string, clientID string, pruneInput bool) (*PartialDecryptResponse, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	sk, hasSk := s.SkSet.Value[clientID]
	if !hasSk {
		return nil, fmt.Errorf("未找到客户端 %s 的密钥", clientID)
	}

	newIDs := make([]string, len(cipherIDs))

	for i, cid := range cipherIDs {
		entry, ok := s.CipherStore[cid]
		if !ok {
			return nil, fmt.Errorf("密文 %s 不存在", cid)
		}
		if !entry.Ciphertext.IDSet().Has(clientID) {
			newIDs[i] = cid
			continue
		}

		// 拷贝密文后执行部分解密（不修改原密文）
		ctCopy := entry.Ciphertext.CopyNew()
		s.Decryptor.PartialDecrypt(ctCopy, sk)

		nid := generateID()
		s.CipherStore[nid] = &CipherEntry{
			Ciphertext: ctCopy,
			ClientID:   "partial_" + clientID,
			Round:      entry.Round,
			LayerTag:   entry.LayerTag,
			ChunkIndex: entry.ChunkIndex,
		}
		newIDs[i] = nid

		if pruneInput {
			delete(s.CipherStore, cid)
		}
	}

	// 计算剩余需要解密的参与方数量
	remaining := 0
	if len(cipherIDs) > 0 {
		if entry, ok := s.CipherStore[newIDs[0]]; ok {
			idset := entry.Ciphertext.IDSet()
			remaining = idset.Size()
		}
	}

	return &PartialDecryptResponse{
		CipherIDs:        newIDs,
		RemainingParties: remaining,
	}, nil
}

// FinalDecrypt 在所有部分解密完成后提取明文
// 此时密文 IDSet 应为空（所有参与方密钥已消除）
func (s *HEService) FinalDecrypt(cipherIDs []string, weightCount int, divideBy float64) (*DecryptResponse, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	if !s.Initialized {
		return nil, fmt.Errorf("系统未初始化")
	}

	var allWeights []float64

	for _, cid := range cipherIDs {
		entry, ok := s.CipherStore[cid]
		if !ok {
			return nil, fmt.Errorf("密文 %s 不存在", cid)
		}

		// 部分解密完毕后直接用空 SkSet 解密（所有 sk 已消除）
		msg := s.Decryptor.Decrypt(entry.Ciphertext, mkrlwe.NewSecretKeySet())
		for _, v := range msg.Value {
			allWeights = append(allWeights, real(v))
		}
	}

	if weightCount > 0 && weightCount < len(allWeights) {
		allWeights = allWeights[:weightCount]
	}
	if divideBy < 0 {
		return nil, fmt.Errorf("divide_by 不能为负数")
	}
	if divideBy > 0 && divideBy != 1.0 {
		for i := range allWeights {
			allWeights[i] /= divideBy
		}
	}

	return &DecryptResponse{
		Weights: allWeights,
		Length:  len(allWeights),
	}, nil
}

// ================================================================
//  密文管理
// ================================================================

// GetCipherInfo 获取单个密文元信息
func (s *HEService) GetCipherInfo(cipherID string) (*CipherInfoResponse, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	entry, ok := s.CipherStore[cipherID]
	if !ok {
		return nil, fmt.Errorf("密文 %s 不存在", cipherID)
	}

	// 提取 IDSet
	var ids []string
	idset := entry.Ciphertext.IDSet()
	for id := range idset.Value {
		ids = append(ids, id)
	}

	return &CipherInfoResponse{
		CipherID:   cipherID,
		IDSet:      ids,
		Level:      entry.Ciphertext.Level(),
		Scale:      entry.Ciphertext.Scale,
		Round:      entry.Round,
		ClientID:   entry.ClientID,
		LayerTag:   entry.LayerTag,
		ChunkIndex: entry.ChunkIndex,
	}, nil
}

// DeleteCipher 删除单个密文
func (s *HEService) DeleteCipher(cipherID string) error {
	s.mu.Lock()
	defer s.mu.Unlock()

	if _, ok := s.CipherStore[cipherID]; !ok {
		return fmt.Errorf("密文 %s 不存在", cipherID)
	}
	delete(s.CipherStore, cipherID)
	return nil
}

// Cleanup 批量清理密文
func (s *HEService) Cleanup(round int) *CleanupResponse {
	s.mu.Lock()
	defer s.mu.Unlock()

	count := 0
	for id, entry := range s.CipherStore {
		if round == 0 || entry.Round == round {
			delete(s.CipherStore, id)
			count++
		}
	}
	return &CleanupResponse{DeletedCount: count}
}

// ================================================================
//  轮次管理
// ================================================================

// AdvanceRound 推进训练轮次
func (s *HEService) AdvanceRound() *AdvanceRoundResponse {
	s.mu.Lock()
	defer s.mu.Unlock()

	prev := s.CurrentRound
	s.CurrentRound++
	return &AdvanceRoundResponse{
		PreviousRound: prev,
		CurrentRound:  s.CurrentRound,
	}
}

// GetStatus 获取系统状态
func (s *HEService) GetStatus() *SystemStatusResponse {
	s.mu.RLock()
	defer s.mu.RUnlock()

	resp := &SystemStatusResponse{
		Initialized:   s.Initialized,
		CurrentRound:  s.CurrentRound,
		RegisteredIDs: append([]string{}, s.ClientList...),
		CipherCount:   len(s.CipherStore),
	}

	if s.Initialized {
		resp.Slots = s.Params.Slots()
		resp.MaxLevel = s.Params.MaxLevel()
	}

	return resp
}
