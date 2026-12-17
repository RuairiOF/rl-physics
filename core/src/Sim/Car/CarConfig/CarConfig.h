#pragma once
#include "../../../BaseInc.h"

RS_NS_START

struct WheelPairConfig {
	// Radius of both wheels
	float wheelRadius;

	// How far out the suspension rests
	float suspensionRestLength;

	// Where the wheel actually connects (suspension start position)
	// NOTE: Y should ALWAYS be positive. It will be automatically negated when creating the second wheel. 
	Vec connectionPointOffset;
};

#define WHEEL_PAIR_CONFIG_SERIALIZATION_FIELDS(name) \
name.connectionPointOffset, name.suspensionRestLength, name.wheelRadius

struct CarConfig {
	// Full size of hitbox (NOT the half-size/extent)
	Vec hitboxSize;

	// Offset of the hitbox (from it's origin)
	// NOTE: Does not effect car's center of mass, that's always at local (0,0,0)
	Vec hitboxPosOffset;

	WheelPairConfig frontWheels, backWheels;

	// Car has three-wheel behavior (psyclops)
	// NOTE: The psyclops actually has 4 wheels, the front two are combined
	// No car actually has only 3 simulated wheels
	bool threeWheels = false;

	// (|yaw| + |pitch| + |roll|) will need to be >= this in order to flip
	// The game's player default is 0.8 (ProfileGamepadSave_TA); 0.5 is the default with no player (PRI_TA, bots)
	float dodgeDeadzone = 0.5f;

	// Player settings, read by PhysicsRevision::GAME_V1 and later (range 1 to 10, default 1).
	// Each scales its axis and clamps to [-1, 1]; at 10 the axis becomes digital.
	// Dodges, flip cancels and the dodge deadzone always read the unscaled stick.
	float airControlSensitivity = 1.f; // "aerial sensitivity": air pitch, yaw and roll
	float steeringSensitivity = 1.f;   // ground steering
};

#define CAR_CONFIG_SERIALIZATION_FIELDS(name) \
name.dodgeDeadzone, name.hitboxPosOffset, name.hitboxSize, \
WHEEL_PAIR_CONFIG_SERIALIZATION_FIELDS(name.frontWheels), \
WHEEL_PAIR_CONFIG_SERIALIZATION_FIELDS(name.backWheels), \
name.airControlSensitivity, name.steeringSensitivity \

// Global car configurations for all car type presets
// NOTE: CAR_CONFIG_PLANK is the batmobile preset
const extern CarConfig
	CAR_CONFIG_OCTANE, CAR_CONFIG_DOMINUS, CAR_CONFIG_PLANK, CAR_CONFIG_BREAKOUT, CAR_CONFIG_HYBRID, CAR_CONFIG_MERC, CAR_CONFIG_PSYCLOPS;

// The same seven types with Rocket League's own numbers (build ++Prime+Update61-CL-537469).
// PhysicsRevision::GAME_V2 uses these; see docs/findings.md, "Hitboxes", and data/hitboxes.json.
// The Batmobile (2016) has its own physics asset, but its box is the Plank's and its wheels are
// within 0.0001 uu of the Plank's.
const extern CarConfig
	CAR_CONFIG_GAME_OCTANE, CAR_CONFIG_GAME_DOMINUS, CAR_CONFIG_GAME_PLANK, CAR_CONFIG_GAME_BREAKOUT,
	CAR_CONFIG_GAME_HYBRID, CAR_CONFIG_GAME_MERC, CAR_CONFIG_GAME_PSYCLOPS;

// If the config's hitbox, wheels and suspension are exactly one of the RocketSim presets above,
// swaps in the game's values for that type and returns true. The player settings are kept.
// Any other config, including one that already holds the game's values, is left as it is.
bool ApplyGameHitbox(CarConfig& config);

RS_NS_END