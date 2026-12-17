#pragma once
#include "../../RLConst.h"
#include "../GameMode.h"

#include "../../DataStream/DataStreamIn.h"
#include "../../DataStream/DataStreamOut.h"

RS_NS_START

enum class DemoMode : byte {
	NORMAL,
	ON_CONTACT,
	DISABLED
};

// Which car rules to simulate
enum class PhysicsRevision : byte {
	// Upstream RocketSim (c2baacb), bit for bit, for replays recorded with it
	ROCKETSIM = 0,

	// Rocket League's own component code for dodges, air control and boost,
	// plus steering and aerial sensitivity (see docs/findings.md)
	GAME_V1 = 1,

	// GAME_V1 plus the game's own hitbox, wheel and suspension numbers for the seven preset types
	// (CAR_CONFIG_GAME_*), with the box built in the game's margin order and the inertia taken from
	// the compound shape, as the game does. Cars built from a RocketSim preset are switched to the
	// game's numbers when they are added, so set this revision before adding cars. Not LATEST yet.
	GAME_V2 = 2,

	LATEST = GAME_V1
};

struct MutatorConfig {

	Vec gravity = Vec(0, 0, RLConst::GRAVITY_Z);

	float
		carMass = RLConst::CAR_MASS_BT,

		// Friction between car and world (arena)
		carWorldFriction = RLConst::CARWORLD_COLLISION_FRICTION,


		carWorldRestitution = RLConst::CARWORLD_COLLISION_RESTITUTION,

		ballMass,
		ballMaxSpeed = RLConst::BALL_MAX_SPEED,
		ballDrag = RLConst::BALL_DRAG,

		// Friction between car and world (arena)
		ballWorldFriction,

		// Restitution between ball and world (arena)
		ballWorldRestitution,

		jumpAccel = RLConst::JUMP_ACCEL,
		jumpImmediateForce = RLConst::JUMP_IMMEDIATE_FORCE,

		boostAccelGround = RLConst::BOOST_ACCEL_GROUND,
		boostAccelAir = RLConst::BOOST_ACCEL_AIR,
		boostUsedPerSecond = RLConst::BOOST_USED_PER_SECOND,

		respawnDelay = RLConst::DEMO_RESPAWN_TIME,
		bumpCooldownTime = RLConst::BUMP_COOLDOWN_TIME,

		boostPadCooldown_Big = RLConst::BoostPads::COOLDOWN_BIG,
		boostPadCooldown_Small = RLConst::BoostPads::COOLDOWN_SMALL,

		carSpawnBoostAmount = RLConst::BOOST_SPAWN_AMOUNT;

	float
		ballHitExtraForceScale = 1,
		bumpForceScale = 1;

	float
		ballRadius;

	bool
		unlimitedFlips = false,
		unlimitedDoubleJumps = false;

	bool rechargeBoostEnabled = false;
	float rechargeBoostPerSecond = RLConst::RECHARGE_BOOST_PER_SECOND;
	float rechargeBoostDelay = RLConst::RECHARGE_BOOST_DELAY;

	DemoMode demoMode = DemoMode::NORMAL;
	bool enableTeamDemos = false;

	// Only used if the game mode has soccar goals (i.e. soccar, heatseeker, snowday)
	float goalBaseThresholdY = RLConst::SOCCAR_GOAL_SCORE_BASE_THRESHOLD_Y;

	// Pin this when storing replays: LATEST moves when the rules are refined
	PhysicsRevision revision = PhysicsRevision::LATEST;

	// GAME_V1 and later also take the game's boost consumption and spawn boost (0.333 of a tank)
	MutatorConfig(GameMode gameMode, PhysicsRevision revision = PhysicsRevision::LATEST);

	void Serialize(DataStreamOut& out) const;
	void Deserialize(DataStreamIn& in);
};

#define MUTATOR_CONFIG_SERIALIZATION_FIELDS \
gravity, carMass, carWorldFriction, carWorldRestitution, ballMass, \
ballMaxSpeed, ballDrag, ballWorldFriction, ballWorldRestitution, jumpAccel, \
jumpImmediateForce, boostAccelGround, boostAccelAir, boostUsedPerSecond, respawnDelay, \
carSpawnBoostAmount, bumpCooldownTime, boostPadCooldown_Big, boostPadCooldown_Small, \
ballHitExtraForceScale, bumpForceScale, ballRadius, unlimitedFlips, unlimitedDoubleJumps, \
rechargeBoostEnabled, rechargeBoostPerSecond, rechargeBoostDelay, \
demoMode, enableTeamDemos, goalBaseThresholdY, revision

RS_NS_END