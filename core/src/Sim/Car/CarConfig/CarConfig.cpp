#include "CarConfig.h"

RS_NS_START

// Default car-type config definitions

// For those confused about the hitbox numbers,
// as any Google search for car hitbox sizes will conflict with this:
// - They are all wrong. The values that Rocket League gives you
//   when you call the function GetLocalCollisionExtent() are
//   slightly larger than the actual values used in simulation.
//
// Why?
// - Idk lol.
//
// How do I know I'm right?
// -  The hitbox values I have produce a matching inertia matrix with real RL,
//    the ones everyone else uses/shares do not.
//
// (rl-physics) Read from the game files (build ++Prime+Update61-CL-537469), the shared sizes are the
// raw physics-asset boxes, and the game pads each box by 1.25 uu per side when it builds the shape,
// so the simulated box is 2.5 uu longer on every axis. GetLocalCollisionExtent() returns that padded
// half size, the same numbers as this table. See docs/findings.md, "Hitboxes".

const static Vec HITBOX_SIZES[7] = { 
	{ 120.507f,	86.6994f,	38.6591f	}, // OCTANE
	{ 130.427f,	85.7799f,	33.8f		}, // DOMINUS
	{ 131.32f,	87.1704f,	31.8944f	}, // PLANK
	{ 133.992f,	83.021f,	32.8f		}, // BREAKOUT
	{ 129.519f,	84.6879f,	36.6591f	}, // HYBRID
	{ 123.22f,	79.2103f,	44.1591f	}, // MERC

	{ 120.507f + 0.134f, 86.6994f + 0.134f,	38.6591f + 0.134f}   // PSYCLOPS
};

const static Vec HITBOX_OFFSETS[7] = { 
	{ 13.8757f,	0, 20.755f	}, 
	{ 9.f,		0, 15.75f	},	
	{ 9.00857f, 0, 12.0942f	},
	{ 12.5f,	0, 11.75f	},
	{ 13.8757f,	0, 20.755f	},
	{ 11.3757f,	0, 21.505f	},

	{ 13.8757f,	0, 15.0f	}
};

constexpr float FRONT_WHEEL_RADS[7] = {
	12.50f, 12.00f, 12.50f, 13.50f, 12.50f, 15.00f, 
	12.50f
};

constexpr float BACK_WHEEL_RADS[7] = {
	15.00f, 13.50f, 17.00f, 15.00f, 15.00f, 15.00f, 
	15.00f
};

constexpr float FRONT_WHEEL_SUS_REST[7] = {
	38.755f, 33.95f, 31.9242f, 29.7f, 38.755f, 39.505f, 
	33.0f
};

constexpr float BACK_WHEEL_SUS_REST[7] = {
	37.055f, 33.85f, 27.9242f, 29.666f, 37.055f, 39.105f, 
	31.3f
};

const static Vec FRONT_WHEELS_OFFSET[7] = { 
	{ 51.25f, 25.90f, 20.755f	}, 
	{ 50.30f, 31.10f, 15.75f	},
	{ 49.97f, 27.80f, 12.0942f	},
	{ 51.50f, 26.67f, 11.75f	},
	{ 51.25f, 25.90f, 20.755f	},
	{ 51.25f, 25.90f, 21.505f	},

	{ 51.25f, 5.000f, 15.000f	},
};

const static Vec BACK_WHEELS_OFFSET[7] = { 
	{ -33.75f, 29.50f, 20.755f	}, 
	{ -34.75f, 33.00f, 15.75f	},
	{ -35.43f, 20.28f, 12.0942f	},
	{ -35.75f, 35.00f, 11.75f	},
	{ -34.00f, 29.50f, 20.755f	},
	{ -33.75f, 29.50f, 21.505f	},

	{ -33.75f, 29.50f, 15.000f	},
};

// Using a macro here for convenience
#define MAKE_CAR_CONFIG(name, index, threeWheels) \
	const CarConfig CAR_CONFIG_##name = { \
		HITBOX_SIZES[index],   \
		HITBOX_OFFSETS[index], \
		{ FRONT_WHEEL_RADS[index], FRONT_WHEEL_SUS_REST[index], FRONT_WHEELS_OFFSET[index] }, \
		{ BACK_WHEEL_RADS[index], BACK_WHEEL_SUS_REST[index], BACK_WHEELS_OFFSET[index] },    \
		threeWheels \
	}

MAKE_CAR_CONFIG(OCTANE, 0, false);
MAKE_CAR_CONFIG(DOMINUS, 1, false);
MAKE_CAR_CONFIG(PLANK, 2, false);
MAKE_CAR_CONFIG(BREAKOUT, 3, false);
MAKE_CAR_CONFIG(HYBRID, 4, false);
MAKE_CAR_CONFIG(MERC, 5, false);
MAKE_CAR_CONFIG(PSYCLOPS, 6, true);

// ---- The game's own values (PhysicsRevision::GAME_V2) ------------------------------------------
// Rocket League, build ++Prime+Update61-CL-537469: HandlingPreset_TA objects in Startup.upk
// (HandlingPresets.Presets.*) and body_tritip_SF.upk (the Psyclops). docs/findings.md, "Hitboxes",
// and data/hitboxes.json give the raw numbers and how each one below follows from them:
//   hitboxSize             = box X, Y, Z + 2.5 (FKAggregateGeom::InstanceNovodexGeom pads 1.25 a side)
//   hitboxPosOffset        = the box's TM translation
//   wheelRadius            = the axle's WheelRadius
//   connectionPointOffset  = LocalRestPosition X, Y, with Z at the box centre (UWheel_TA::Init)
//   suspensionRestLength   = box centre Z - LocalRestPosition Z + 12 (12 = SuspensionTravel)
// Each number is the float that makes Car::_BulletSetup hand Bullet exactly what the game hands it.
// Three rest lengths cannot be hit exactly through (rest - 12) * 0.02 and are one float step
// (about 1e-7 uu) off: the Octane and Hybrid front and the Dominus back.

const static Vec GAME_HITBOX_SIZES[7] = {
	{ 120.507378f, 86.6994019f, 38.6590729f }, // OCTANE   (Presets.Octane)
	{ 130.426773f, 85.7799454f, 33.7999992f }, // DOMINUS  (Presets.MuscleCar)
	{ 131.319778f, 87.1703644f, 31.8944016f }, // PLANK    (Presets.Plank)
	{ 133.992355f, 83.0209961f, 32.7999992f }, // BREAKOUT (Presets.LongCar)
	{ 129.519196f, 84.6878662f, 36.6590729f }, // HYBRID   (Presets.Hybrid)
	{ 123.22023f,  79.2103043f, 44.1590729f }, // MERC     (Presets.Merc)

	{ 120.507378f, 86.6994019f, 38.6590729f }  // PSYCLOPS (body_tritip.Body_Tritip_Handling): the Octane's box
};

const static Vec GAME_HITBOX_OFFSETS[7] = {
	{ 13.8756599f, 0, 20.7549877f },
	{ 9.f,         0, 15.75f      },
	{ 9.00857162f, 0, 12.0942001f },
	{ 12.5f,       0, 11.75f      },
	{ 13.8756599f, 0, 20.7549877f },
	{ 11.3756599f, 0, 21.5049877f },

	{ 13.8756599f, 0, 15.0049896f }
};

constexpr float GAME_FRONT_WHEEL_RADS[7] = {
	12.50f, 12.00f, 12.50f, 13.50f, 12.50f, 15.00f,
	12.50f
};

constexpr float GAME_BACK_WHEEL_RADS[7] = {
	15.00f, 13.50f, 17.00f, 15.00f, 15.00f, 15.00f,
	15.00f
};

constexpr float GAME_FRONT_WHEEL_SUS_REST[7] = {
	38.7549896f, 33.9500008f, 31.9242001f, 29.7000008f, 38.7549896f, 39.5049858f,
	33.0049896f
};

constexpr float GAME_BACK_WHEEL_SUS_REST[7] = {
	37.0549889f, 33.8500023f, 27.9242001f, 29.6599998f, 37.0549889f, 39.1049881f,
	31.3049889f
};

const static Vec GAME_FRONT_WHEELS_OFFSET[7] = {
	{ 51.25f,      25.9f,       20.7549877f },
	{ 50.3f,       31.1f,       15.75f      },
	{ 49.9700012f, 27.7999039f, 12.0942001f },
	{ 51.5f,       26.6700001f, 11.75f      },
	{ 51.25f,      25.9f,       20.7549877f },
	{ 51.25f,      25.9f,       21.5049877f },

	{ 51.25f,      5.f,         15.0049896f }
};

const static Vec GAME_BACK_WHEELS_OFFSET[7] = {
	{ -33.75f,      29.5f,       20.7549877f },
	{ -34.75f,      33.f,        15.75f      },
	{ -35.4300003f, 20.2800045f, 12.0942001f },
	{ -35.75f,      35.f,        11.75f      },
	{ -34.f,        29.5f,       20.7549877f },
	{ -33.75f,      29.5f,       21.5049877f },

	{ -34.25f,      29.5f,       15.0049896f }
};

#define MAKE_GAME_CAR_CONFIG(name, index, threeWheels) \
	const CarConfig CAR_CONFIG_GAME_##name = { \
		GAME_HITBOX_SIZES[index],   \
		GAME_HITBOX_OFFSETS[index], \
		{ GAME_FRONT_WHEEL_RADS[index], GAME_FRONT_WHEEL_SUS_REST[index], GAME_FRONT_WHEELS_OFFSET[index] }, \
		{ GAME_BACK_WHEEL_RADS[index], GAME_BACK_WHEEL_SUS_REST[index], GAME_BACK_WHEELS_OFFSET[index] },    \
		threeWheels \
	}

MAKE_GAME_CAR_CONFIG(OCTANE, 0, false);
MAKE_GAME_CAR_CONFIG(DOMINUS, 1, false);
MAKE_GAME_CAR_CONFIG(PLANK, 2, false);
MAKE_GAME_CAR_CONFIG(BREAKOUT, 3, false);
MAKE_GAME_CAR_CONFIG(HYBRID, 4, false);
MAKE_GAME_CAR_CONFIG(MERC, 5, false);
MAKE_GAME_CAR_CONFIG(PSYCLOPS, 6, true);

static bool SameWheels(const WheelPairConfig& a, const WheelPairConfig& b) {
	return
		a.wheelRadius == b.wheelRadius &&
		a.suspensionRestLength == b.suspensionRestLength &&
		a.connectionPointOffset == b.connectionPointOffset;
}

static bool SameHitbox(const CarConfig& a, const CarConfig& b) {
	return
		a.hitboxSize == b.hitboxSize &&
		a.hitboxPosOffset == b.hitboxPosOffset &&
		SameWheels(a.frontWheels, b.frontWheels) &&
		SameWheels(a.backWheels, b.backWheels) &&
		a.threeWheels == b.threeWheels;
}

bool ApplyGameHitbox(CarConfig& config) {
	const CarConfig* rocketSim[7] = {
		&CAR_CONFIG_OCTANE, &CAR_CONFIG_DOMINUS, &CAR_CONFIG_PLANK, &CAR_CONFIG_BREAKOUT,
		&CAR_CONFIG_HYBRID, &CAR_CONFIG_MERC, &CAR_CONFIG_PSYCLOPS
	};
	const CarConfig* game[7] = {
		&CAR_CONFIG_GAME_OCTANE, &CAR_CONFIG_GAME_DOMINUS, &CAR_CONFIG_GAME_PLANK, &CAR_CONFIG_GAME_BREAKOUT,
		&CAR_CONFIG_GAME_HYBRID, &CAR_CONFIG_GAME_MERC, &CAR_CONFIG_GAME_PSYCLOPS
	};

	for (int i = 0; i < 7; i++) {
		if (SameHitbox(config, *rocketSim[i])) {
			config.hitboxSize = game[i]->hitboxSize;
			config.hitboxPosOffset = game[i]->hitboxPosOffset;
			config.frontWheels = game[i]->frontWheels;
			config.backWheels = game[i]->backWheels;
			config.threeWheels = game[i]->threeWheels;
			return true;
		}
	}
	return false;
}

RS_NS_END