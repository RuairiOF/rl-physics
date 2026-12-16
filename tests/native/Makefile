# Native scenario harness. `make` builds against core/ (this repo); `make upstream RS=path/to/RocketSim`
# builds the same harness against an upstream RocketSim checkout for bit-for-bit comparison.
CORE ?= ../../core
RS ?= ../../../RocketSim
CXX ?= clang++
CXXFLAGS ?= -O2 -std=c++20 -DNDEBUG -w

CORE_SRCS := $(shell find $(CORE)/libsrc/bullet3-3.24 -name '*.cpp') $(shell find $(CORE)/src -name '*.cpp')
CORE_OBJS := $(patsubst $(CORE)/%.cpp,obj/core/%.o,$(CORE_SRCS))
UP_SRCS = $(if $(wildcard $(RS)/src),$(shell find $(RS)/libsrc/bullet3-3.24 -name '*.cpp') $(shell find $(RS)/src -name '*.cpp'))
UP_OBJS = $(patsubst $(RS)/%.cpp,obj/upstream/%.o,$(UP_SRCS))

harness: $(CORE_OBJS) harness.cpp
	$(CXX) $(CXXFLAGS) -I$(CORE)/src harness.cpp $(CORE_OBJS) -o $@

upstream: harness-upstream
harness-upstream: $(UP_OBJS) harness.cpp
	$(CXX) $(CXXFLAGS) -DUPSTREAM -I$(RS)/src harness.cpp $(UP_OBJS) -o $@

obj/core/%.o: $(CORE)/%.cpp
	@mkdir -p $(dir $@)
	@$(CXX) $(CXXFLAGS) -c $< -o $@
obj/upstream/%.o: $(RS)/%.cpp
	@mkdir -p $(dir $@)
	@$(CXX) $(CXXFLAGS) -c $< -o $@

clean:
	rm -rf obj harness harness-upstream
.PHONY: upstream clean
