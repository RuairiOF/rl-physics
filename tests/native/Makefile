# Native scenario harness. `make` builds against core/ (this repo); `make upstream RS=path/to/RocketSim`
# builds the same harness against an upstream RocketSim checkout for bit-for-bit comparison.
# `make baseline` builds harness-baseline from an earlier commit of this repo (BASE, default the last
# commit before PhysicsRevision::GAME_V2), so the tests can show the older revisions are unchanged.
CORE ?= ../../core
RS ?= ../../../RocketSim
CXX ?= clang++
CXXFLAGS ?= -O2 -std=c++20 -DNDEBUG -w
BASE ?= 60f05c6

CORE_SRCS := $(shell find $(CORE)/libsrc/bullet3-3.24 -name '*.cpp') $(shell find $(CORE)/src -name '*.cpp')
CORE_OBJS := $(patsubst $(CORE)/%.cpp,obj/core/%.o,$(CORE_SRCS))
UP_SRCS = $(if $(wildcard $(RS)/src),$(shell find $(RS)/libsrc/bullet3-3.24 -name '*.cpp') $(shell find $(RS)/src -name '*.cpp'))
UP_OBJS = $(patsubst $(RS)/%.cpp,obj/upstream/%.o,$(UP_SRCS))

harness: $(CORE_OBJS) harness.cpp
	$(CXX) $(CXXFLAGS) -I$(CORE)/src harness.cpp $(CORE_OBJS) -o $@

baseline: harness-baseline
harness-baseline:
	rm -rf obj/baseline && mkdir -p obj/baseline
	git -C ../.. archive $(BASE) core tests/native | tar -x -C obj/baseline
	$(MAKE) -C obj/baseline/tests/native harness
	cp obj/baseline/tests/native/harness $@

upstream: harness-upstream
harness-upstream: $(UP_OBJS) harness.cpp
	$(CXX) $(CXXFLAGS) -DUPSTREAM -I$(RS)/src harness.cpp $(UP_OBJS) -o $@

obj/core/%.o: $(CORE)/%.cpp
	@mkdir -p $(dir $@)
	@$(CXX) $(CXXFLAGS) -MMD -MP -c $< -o $@
obj/upstream/%.o: $(RS)/%.cpp
	@mkdir -p $(dir $@)
	@$(CXX) $(CXXFLAGS) -c $< -o $@

-include $(CORE_OBJS:.o=.d)

clean:
	rm -rf obj harness harness-upstream harness-baseline
.PHONY: baseline upstream clean
