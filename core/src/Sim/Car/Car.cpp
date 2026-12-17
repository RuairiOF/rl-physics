#include "Car.h"
#include "../../RLConst.h"

#include "../../../libsrc/bullet3-3.24/BulletDynamics/Dynamics/btDynamicsWorld.h"
#include "../CollisionMasks.h"

RS_NS_START

// Update our internal state from bullet and return it
CarState Car::GetState() {
	_internalState.pos = _rigidBody.getWorldTransform().m_origin * BT_TO_UU;

	// NOTE: rotMat already updated at the start of Car::_PostTickUpdate()

	_internalState.vel = _rigidBody.m_linearVelocity * BT_TO_UU;

	_internalState.angVel = _rigidBody.m_angularVelocity;

	return _internalState;
}

// Update our bullet stuff to this new state, replace our internal state with it
void Car::SetState(const CarState& state) {
	btTransform rbTransform;
	rbTransform.setOrigin(state.pos * UU_TO_BT);
	rbTransform.setBasis(state.rotMat);
	_rigidBody.getWorldTransform() = rbTransform;
	_rigidBody.m_linearVelocity = state.vel * UU_TO_BT;
	_rigidBody.m_angularVelocity = state.angVel;
	_rigidBody.updateInertiaTensor();

	_velocityImpulseCache = { 0, 0, 0 };

	_internalState = state;
	_internalState.tickCountSinceUpdate = 0;
}

void Car::Demolish(float respawnDelay) {
	_internalState.isDemoed = true;
	_internalState.demoRespawnTimer = respawnDelay;
}

void Car::Respawn(GameMode gameMode, int seed, float boostAmount) {
	using namespace RLConst;

	CarState newState = CarState();

	int spawnPosIndex = Math::RandInt(0, CAR_RESPAWN_LOCATION_AMOUNT, seed);

	const CarSpawnPos* spawnPosArray;
	switch (gameMode) {
	case GameMode::HOOPS:
		spawnPosArray = CAR_RESPAWN_LOCATIONS_HOOPS;
		break;
	case GameMode::DROPSHOT:
		spawnPosArray = CAR_RESPAWN_LOCATIONS_DROPSHOT;
		break;
	default:
		spawnPosArray = CAR_RESPAWN_LOCATIONS_SOCCAR;
	}

	CarSpawnPos spawnPos = spawnPosArray[spawnPosIndex];

	newState.pos = Vec(spawnPos.x, spawnPos.y * (team == Team::BLUE ? 1 : -1), CAR_RESPAWN_Z);
	newState.rotMat = Angle(spawnPos.yawAng + (team == Team::BLUE ? 0 : M_PI), 0.f, 0.f).ToRotMat();

	newState.boost = boostAmount;
	this->SetState(newState);
}

void Car::_PreTickUpdate(GameMode gameMode, float tickTime, const MutatorConfig& mutatorConfig) {
	using namespace RLConst;

#ifndef RS_MAX_SPEED
	// Fix inputs
	controls.ClampFix();
#endif

	assert(_bulletVehicle.getNumWheels() == 4 || _bulletVehicle.getNumWheels() == 3);

	{ // Update simulation state
		if (_internalState.isDemoed) {
			_internalState.demoRespawnTimer = RS_MAX(_internalState.demoRespawnTimer - tickTime, 0);
			if (_internalState.demoRespawnTimer == 0)
				Respawn(gameMode, -1, mutatorConfig.carSpawnBoostAmount);

			// Disable rigidbody simulation
			_rigidBody.m_activationState1 = DISABLE_SIMULATION;
			_rigidBody.m_collisionFlags |= btCollisionObject::CF_NO_CONTACT_RESPONSE;

			// Don't bother updating anything
		} else {
			// Prevent the car's RB from becoming inactive
			_rigidBody.m_activationState1 = ACTIVE_TAG;
			_rigidBody.m_collisionFlags &= ~btCollisionObject::CF_NO_CONTACT_RESPONSE;
		}
	}

	if (_internalState.isDemoed)
		return; // No other updates need to occur

	// Do first part of the btVehicleRL update (update wheel transforms, do traces, calculate friction impulses) 
	_bulletVehicle.updateVehicleFirst(tickTime);

	btMatrix3x3 basis = _rigidBody.getWorldTransform().m_basis;

	bool jumpPressed = controls.jump && !_internalState.lastControls.jump;

	// Update wheelsWithContact
	int numWheelsInContact = 0;
	for (int i = 0; i < _bulletVehicle.m_wheelInfo.size(); i++) {
		bool inContact = _bulletVehicle.m_wheelInfo[i].m_raycastInfo.m_isInContact;
		_internalState.wheelsWithContact[i] = inContact;
		numWheelsInContact += inContact;
	}

	{ // Update isOnGround
		_internalState.isOnGround = numWheelsInContact >= 3;
	}

	float forwardSpeed_UU = _bulletVehicle.getForwardSpeed() * BT_TO_UU;
	_UpdateWheels(tickTime, mutatorConfig, numWheelsInContact, forwardSpeed_UU);

	bool rocketSim = mutatorConfig.revision == PhysicsRevision::ROCKETSIM;
	if (rocketSim) {
		if (numWheelsInContact < 3) {
			_UpdateAirTorque(tickTime, mutatorConfig, numWheelsInContact == 0);
		} else {
			_internalState.isFlipping = false;
		}

		_UpdateJump(tickTime, mutatorConfig, jumpPressed);
		_UpdateAutoFlip(tickTime, mutatorConfig, jumpPressed);

		_UpdateDoubleJumpOrFlip(tickTime, mutatorConfig, jumpPressed, forwardSpeed_UU);
	} else {
		// The game's order: jump presses first (Car_TA.OnJumpPressed), then each car component
		// steps in its archetype order (AirControl, Boost, Jump, DoubleJump, Dodge, FlipCar).
		// Air control reads the dodge state set by this tick's jump press.
		_UpdateJump(tickTime, mutatorConfig, jumpPressed);
		_UpdateAutoFlip(tickTime, mutatorConfig, jumpPressed);
		_UpdateDodgeGame(tickTime, mutatorConfig, jumpPressed, forwardSpeed_UU);

		// Keyboard air pitch safety (PlayerController_TA.ApplyAirPitchSafety). Off the ground with
		// the nose-down key still held from driving, air control ignores that pitch until the key
		// is released or roll is used. The dodge keeps the held pitch: DodgeForward is taken
		// before the safety runs.
		float airPitch = controls.pitch;
		if (_internalState.isOnGround)
			_internalState.hasPitchedOrRolled = false;
		if (controls.airPitchSafety && !_internalState.hasPitchedOrRolled) {
			if (controls.pitch >= 0 || abs(controls.roll) > 0)
				_internalState.hasPitchedOrRolled = true;
			else
				airPitch = 0;
		}

		// CarComponent_AirControl_TA is active only with no wheel touching anything
		if (numWheelsInContact == 0 && !_internalState.isAutoFlipping)
			_UpdateAirControlGame(tickTime, mutatorConfig, airPitch);
	}

	if (controls.throttle && ((numWheelsInContact > 0 && numWheelsInContact < 4) || _internalState.worldContact.hasContact))
		_UpdateAutoRoll(tickTime, mutatorConfig, numWheelsInContact);

	_internalState.worldContact.hasContact = false;

	// Complete the btVehicleRL update (does suspension and applies wheel forces)
	_bulletVehicle.updateVehicleSecond(tickTime);

	if (rocketSim) {
		_UpdateBoost(tickTime, mutatorConfig, forwardSpeed_UU);
	} else {
		_UpdateBoostGame(tickTime, mutatorConfig);
		_UpdateTimersGame(tickTime);
	}
}

void Car::_PostTickUpdate(GameMode gameMode, float tickTime, const MutatorConfig& mutatorConfig) {

	if (_internalState.isDemoed)
		return;

	_internalState.rotMat = _rigidBody.getWorldTransform().m_basis;

	{ // Update supersonic
		float speedSquared = (_rigidBody.m_linearVelocity * BT_TO_UU).length2();

		if (_internalState.isSupersonic && _internalState.supersonicTime < RLConst::SUPERSONIC_MAINTAIN_MAX_TIME) {
			_internalState.isSupersonic =
				(speedSquared >= RLConst::SUPERSONIC_MAINTAIN_MIN_SPEED * RLConst::SUPERSONIC_MAINTAIN_MIN_SPEED);
		} else {
			_internalState.isSupersonic =
				(speedSquared >= RLConst::SUPERSONIC_START_SPEED * RLConst::SUPERSONIC_START_SPEED);
		}

		if (_internalState.isSupersonic) {
			_internalState.supersonicTime += tickTime;
		} else {
			_internalState.supersonicTime = 0;
		}
	}

	// Update car contact cooldown timer
	if (_internalState.carContact.cooldownTimer > 0)
		_internalState.carContact.cooldownTimer = RS_MAX(_internalState.carContact.cooldownTimer - tickTime, 0);

	_internalState.lastControls = controls;
}

void Car::_FinishPhysicsTick(const MutatorConfig& mutatorConfig) {
	using namespace RLConst;

	if (_internalState.isDemoed)
		return;

	// Add velocity cache
	if (!_velocityImpulseCache.IsZero()) {
		_rigidBody.m_linearVelocity += _velocityImpulseCache;
		_velocityImpulseCache = { 0,0,0 };
	}

	{ // Limit velocities
		btVector3
			vel = _rigidBody.m_linearVelocity,
			angVel = _rigidBody.m_angularVelocity;

		if (vel.length2() > (CAR_MAX_SPEED * UU_TO_BT) * (CAR_MAX_SPEED * UU_TO_BT))
			vel = vel.normalized() * (CAR_MAX_SPEED * UU_TO_BT);

		if (angVel.length2() > (CAR_MAX_ANG_SPEED * CAR_MAX_ANG_SPEED))
			angVel = angVel.normalized() * CAR_MAX_ANG_SPEED;

		_rigidBody.m_linearVelocity = vel;
		_rigidBody.m_angularVelocity = angVel;
	}

	_internalState.tickCountSinceUpdate++;
}

btVector3 Car::_CalcLocalInertia(float mass, PhysicsRevision revision) const {
	btVector3 inertia(0, 0, 0);
	if (revision >= PhysicsRevision::GAME_V2) {
		// The game takes it from the compound shape (btCompoundShape::calculateLocalInertia, 0x14028a430)
		_compoundShape.calculateLocalInertia(mass, inertia);
	} else {
		_childHitboxShape.calculateLocalInertia(mass, inertia);
	}
	return inertia;
}

void Car::_BulletSetup(GameMode gameMode, btDynamicsWorld* bulletWorld, const MutatorConfig& mutatorConfig) {
	// GAME_V2: the game's own numbers for the seven preset hitbox types
	if (mutatorConfig.revision >= PhysicsRevision::GAME_V2)
		ApplyGameHitbox(config);

	// Set up rigidbody and collision shapes
	_childHitboxShape = btBoxShape((config.hitboxSize * UU_TO_BT) / 2);
	if (mutatorConfig.revision >= PhysicsRevision::GAME_V2) {
		// The game's btBoxShape constructor (0x140281de0) sets the safe margin first and then takes it
		// off the half extents, so the box's outer size is the full hitbox size. Bullet 3.24 takes the
		// default 0.04 off before it lowers the margin, which leaves the box up to 0.81 uu smaller on
		// each axis (the Plank). ROCKETSIM and GAME_V1 keep that.
		btVector3 halfExtents = (config.hitboxSize * UU_TO_BT) / 2;
		btScalar margin = _childHitboxShape.getMargin();
		_childHitboxShape.setImplicitShapeDimensions(halfExtents - btVector3(margin, margin, margin));
	}
	_compoundShape = btCompoundShape(false, 1);

	btTransform hitboxOffsetTransform = btTransform();
	hitboxOffsetTransform.setIdentity();
	hitboxOffsetTransform.setOrigin(config.hitboxPosOffset * UU_TO_BT);
	_compoundShape.addChildShape(hitboxOffsetTransform, &_childHitboxShape);

	btVector3 localInertia = _CalcLocalInertia(RLConst::CAR_MASS_BT, mutatorConfig.revision);

	btRigidBody::btRigidBodyConstructionInfo rbInfo
		= btRigidBody::btRigidBodyConstructionInfo(RLConst::CAR_MASS_BT, NULL, &_compoundShape, localInertia);

	btTransform carTransform = btTransform();
	carTransform.setIdentity();
	rbInfo.m_startWorldTransform = carTransform;

	_rigidBody = btRigidBody(rbInfo);
	_rigidBody.setUserIndex(BT_USERINFO_TYPE_CAR);
	_rigidBody.setUserPointer(this);

	_rigidBody.m_collisionFlags |= btCollisionObject::CF_CUSTOM_MATERIAL_CALLBACK;

	_rigidBody.m_friction = RLConst::CAR_COLLISION_FRICTION;
	_rigidBody.m_restitution = RLConst::CAR_COLLISION_RESTITUTION;

	// Disable gyroscopic force
	_rigidBody.m_rigidbodyFlags = 0;
	
	// We want our car and our suspension rays to collide with the dropshot floor
	int extraCollisionMask = CollisionMasks::DROPSHOT_FLOOR;

	// Add rigidbody to world
	bulletWorld->addRigidBody(
		&_rigidBody, btBroadphaseProxy::DefaultFilter | extraCollisionMask, btBroadphaseProxy::AllFilter
	);

	{ // Set up actual vehicle stuff
		_bulletVehicleRaycaster = btDefaultVehicleRaycaster(bulletWorld);

		btVehicleRL::btVehicleTuning tuning = btVehicleRL::btVehicleTuning();

		_bulletVehicle = btVehicleRL(tuning, &_rigidBody, &_bulletVehicleRaycaster, bulletWorld, extraCollisionMask);

		// Match RL with X forward, Y right, Z up
		_bulletVehicle.setCoordinateSystem(1, 2, 0);

		// Set up wheel directions with RL coordinate system
		btVector3 wheelDirectionCS(0, 0, -1), wheelAxleCS(0, -1, 0);

		{ // Set up wheels
			int numWheels = 4;//config.threeWheels ? 3 : 4;
			for (int i = 0; i < numWheels; i++) {
				bool front = i < 2;
				if (numWheels == 3)
					front = i == 0;

				bool left = i % 2;

				float radius = front ? config.frontWheels.wheelRadius : config.backWheels.wheelRadius;
				btVector3 wheelRayStartOffset =
					front ? config.frontWheels.connectionPointOffset : config.backWheels.connectionPointOffset;

				if (left)
					wheelRayStartOffset.y() *= -1;

				float suspensionRestLength =
					front ? config.frontWheels.suspensionRestLength : config.backWheels.suspensionRestLength;

				suspensionRestLength -= RLConst::BTVehicle::MAX_SUSPENSION_TRAVEL;

				_bulletVehicle.addWheel(
					wheelRayStartOffset * UU_TO_BT,
					wheelDirectionCS, wheelAxleCS,
					suspensionRestLength * UU_TO_BT,
					radius * UU_TO_BT, tuning, true);

				{ // Fix wheel info data
					using namespace RLConst::BTVehicle;

					btWheelInfoRL& wheelInfo = _bulletVehicle.m_wheelInfo[i];
					wheelInfo.m_suspensionStiffness = SUSPENSION_STIFFNESS;
					wheelInfo.m_wheelsDampingCompression = WHEELS_DAMPING_COMPRESSION;
					wheelInfo.m_wheelsDampingRelaxation = WHEELS_DAMPING_RELAXATION;
					wheelInfo.m_maxSuspensionTravelCm = (MAX_SUSPENSION_TRAVEL * UU_TO_BT) * 100; // Same for all cars (hopefully)
					wheelInfo.m_maxSuspensionForce = FLT_MAX; // Don't think there's a limit
					wheelInfo.m_bIsFrontWheel = front;
					wheelInfo.m_suspensionForceScale = front ? SUSPENSION_FORCE_SCALE_FRONT : SUSPENSION_FORCE_SCALE_BACK;
				}
			}
		}
	}

	_internalState.boost = mutatorConfig.carSpawnBoostAmount;
}

bool CarState::HasFlipOrJump() const {
	return 
		isOnGround || 
		(!hasFlipped && !hasDoubleJumped && airTimeSinceJump < RLConst::DOUBLEJUMP_MAX_DELAY);
}

bool CarState::HasFlipReset() const {
	return !isOnGround && HasFlipOrJump() && !hasJumped;
}

bool CarState::GotFlipReset() const {
	return !isOnGround && !hasJumped;
}

void CarState::Serialize(DataStreamOut& out) const {
	ballHitInfo.Serialize(out);

	out.WriteMultiple(
		CARSTATE_SERIALIZATION_FIELDS
	);
}

void CarState::Deserialize(DataStreamIn& in) {

	ballHitInfo.Deserialize(in);

	in.ReadMultiple(
		CARSTATE_SERIALIZATION_FIELDS
	);
}

void Car::Serialize(DataStreamOut& out) {
	out.WriteMultiple(CAR_CONTROLS_SERIALIZATION_FIELDS(controls));
	out.WriteMultiple(CAR_CONFIG_SERIALIZATION_FIELDS(config));
	GetState().Serialize(out);
}

void Car::_Deserialize(DataStreamIn& in) {
	in.ReadMultiple(CAR_CONTROLS_SERIALIZATION_FIELDS(controls));
	in.ReadMultiple(CAR_CONFIG_SERIALIZATION_FIELDS(config));
	CarState newState;
	newState.Deserialize(in);
	_internalState = newState;
}

// Shared by VehicleSim_TA (steering) and CarComponent_AirControl_TA (air pitch, yaw, roll):
// RocketLeague.exe 0x1403a05b0. At the maximum sensitivity the axis becomes digital.
static float GameScaleInput(float value, float sensitivity) {
	using namespace RLConst::Game;
	if (sensitivity > SENSITIVITY_MAX || abs(sensitivity - SENSITIVITY_MAX) < SENSITIVITY_MAX_TOLERANCE)
		value = (value > 0) ? 1.f : ((value < 0) ? -1.f : 0.f);
	value *= sensitivity;
	if (value < -1)
		return -1;
	return RS_MIN(value, 1.f);
}

// UE3 FVector::SafeNormal, as inlined in RocketLeague.exe
static Vec GameSafeNormal(const Vec& v) {
	float squareSum = (v.y * v.y + v.x * v.x) + v.z * v.z;
	if (squareSum == 1.f)
		return v;
	if (squareSum < RLConst::Game::SMALL_NUMBER)
		return Vec(0, 0, 0);
	float scale = 1.f / sqrtf(squareSum);
	return Vec(v.x * scale, v.y * scale, v.z * scale);
}

// UnrealScript Round() (appRound): SSE round-to-nearest of 2x + 0.5, halved, so halves round up
static float GameRound(float f) {
	int32_t twice = (int32_t)nearbyintf(f + f + 0.5f);
	return (float)((twice >= 0) ? twice / 2 : -((1 - twice) / 2));
}

static bool GameAnyAbove(const btVector3& v, float eps) {
	return abs(v.x()) >= eps || abs(v.y()) >= eps || abs(v.z()) >= eps;
}

void Car::_UpdateWheels(float tickTime, const MutatorConfig& mutatorConfig, int numWheelsInContact, float forwardSpeed_UU) {
	using namespace RLConst;

	float absForwardSpeed_UU = abs(forwardSpeed_UU);

	bool wheelsHaveWorldContact = false;
	for (int i = 0; i < _bulletVehicle.m_wheelInfo.size(); i++)
		wheelsHaveWorldContact |= _bulletVehicle.m_wheelInfo[i].m_isInContactWithWorld;

	{ // Increase/decrease handbrake value from input
		if (controls.handbrake) {
			_internalState.handbrakeVal += POWERSLIDE_RISE_RATE * tickTime;
		} else {
			_internalState.handbrakeVal -= POWERSLIDE_FALL_RATE * tickTime;
		}
		_internalState.handbrakeVal = RS_CLAMP(_internalState.handbrakeVal, 0, 1);
	}

	float realThrottle = controls.throttle;
	float realBrake = 0;

	if (controls.boost && _internalState.boost > 0) {
		// Car_TA.SetVehicleInput only forces full throttle while on the ground
		if (mutatorConfig.revision == PhysicsRevision::ROCKETSIM || _internalState.isOnGround)
			realThrottle = 1;
	}

	{ // Update throttle/brake forces
		float driveSpeedScale = DRIVE_SPEED_TORQUE_FACTOR_CURVE.GetOutput(absForwardSpeed_UU);

		float engineThrottle = realThrottle;

		if (controls.handbrake) {
			// Real throttle is unchanged from the input throttle when powersliding
		} else {
			float absThrottle = abs(realThrottle);

			if (absThrottle >= THROTTLE_DEADZONE) {
				if (absForwardSpeed_UU > STOPPING_FORWARD_VEL && RS_SGN(realThrottle) != RS_SGN(forwardSpeed_UU)) {
					// Full brake is applied if we are trying to drive in the opposite direction
					realBrake = 1;

					if (absForwardSpeed_UU > BRAKING_NO_THROTTLE_SPEED_THRESH) {
						// Kill actual throttle (we can't throttle and brake at the same time, even backwards)
						engineThrottle = 0;
					}
				}
			} else {
				// No throttle, we are coasting
				engineThrottle = 0;

				// Apply coasting brake, we full-break when coasting very slowly
				bool shouldFullStop = (absForwardSpeed_UU < STOPPING_FORWARD_VEL);
				realBrake = shouldFullStop ? 1 : COASTING_BRAKE_FACTOR;
			}
		}

		if (numWheelsInContact < 3)
			driveSpeedScale /= 4;

		float driveEngineForce = engineThrottle * (THROTTLE_TORQUE_AMOUNT * UU_TO_BT) * driveSpeedScale;
		float driveBrakeForce = realBrake * (BRAKE_TORQUE_AMOUNT * UU_TO_BT);
		for (int i = 0; i < _bulletVehicle.m_wheelInfo.size(); i++) {
			_bulletVehicle.m_wheelInfo[i].m_engineForce = driveEngineForce;
			_bulletVehicle.m_wheelInfo[i].m_brake = driveBrakeForce;
		}
	}

	{ // Update steering
		float steerAngle = (config.threeWheels ? STEER_ANGLE_FROM_SPEED_CURVE_THREEWHEEL : STEER_ANGLE_FROM_SPEED_CURVE).GetOutput(absForwardSpeed_UU);

		if (_internalState.handbrakeVal) {
			steerAngle +=
				(POWERSLIDE_STEER_ANGLE_FROM_SPEED_CURVE.GetOutput(absForwardSpeed_UU) - steerAngle)
				* _internalState.handbrakeVal;
		}

		if (mutatorConfig.revision == PhysicsRevision::ROCKETSIM) {
			steerAngle *= controls.steer;
		} else {
			// VehicleSim_TA applies the steering sensitivity to the steer input
			steerAngle *= GameScaleInput(controls.steer, config.steeringSensitivity);
		}
		_bulletVehicle.m_wheelInfo[0].m_steerAngle = steerAngle;
		_bulletVehicle.m_wheelInfo[1].m_steerAngle = steerAngle;
	}

	{ // Update friction
		for (int i = 0; i < _bulletVehicle.m_wheelInfo.size(); i++) {
			auto& wheel = _bulletVehicle.m_wheelInfo[i];
			if (wheel.m_raycastInfo.m_groundObject) {

				btVector3
					vel = _rigidBody.m_linearVelocity,
					angularVel = _rigidBody.m_angularVelocity;

				btVector3
					latDir = wheel.m_worldTransform.getBasis().getColumn(1),
					longDir = latDir.cross(wheel.m_raycastInfo.m_contactNormalWS);

				float frictionCurveInput = 0;

				btVector3 wheelDelta = wheel.m_raycastInfo.m_hardPointWS - _rigidBody.getWorldTransform().m_origin;

				auto crossVec = (angularVel.cross(wheelDelta) + vel) * BT_TO_UU;

				float baseFriction = abs(crossVec.dot(latDir));

				// Significant friction results in lateral slip
				if (baseFriction > 5)
					frictionCurveInput = baseFriction / (abs(crossVec.dot(longDir)) + baseFriction);

				float latFriction = (config.threeWheels ? LAT_FRICTION_CURVE_THREEWHEEL : LAT_FRICTION_CURVE).GetOutput(frictionCurveInput);
				float longFriction = LONG_FRICTION_CURVE.GetOutput(frictionCurveInput);

				if (_internalState.handbrakeVal) {
					float handbrakeAmount = _internalState.handbrakeVal;

					latFriction *= (HANDBRAKE_LAT_FRICTION_FACTOR_CURVE.GetOutput(frictionCurveInput) - 1) * handbrakeAmount + 1;
					longFriction *= (HANDBRAKE_LONG_FRICTION_FACTOR_CURVE.GetOutput(frictionCurveInput) - 1) * handbrakeAmount + 1;
				} else {
					longFriction = 1; // If we aren't powersliding, it's not scaled down
				}

				bool isContactSticky = realThrottle != 0;

				if (isContactSticky) {
					// Keep current friction values
				} else {
					// Scale friction down with non-sticky friction curve
					float nonStickyScale = NON_STICKY_FRICTION_FACTOR_CURVE.GetOutput(wheel.m_raycastInfo.m_contactNormalWS.z());
					latFriction *= nonStickyScale;
					longFriction *= nonStickyScale;
				}

				wheel.m_latFriction = latFriction;
				wheel.m_longFriction = longFriction;
			}
		}
	}

	// Update sticky forces if at least 1 wheel has world contact
	if (wheelsHaveWorldContact) {
		btVector3 upwardsDir = _bulletVehicle.getUpwardsDirFromWheelContacts();

		bool fullStick = (realThrottle != 0) || (absForwardSpeed_UU > STOPPING_FORWARD_VEL);

		float stickyForceScale = config.threeWheels ? 0 : 0.5f;
		if (fullStick)
			stickyForceScale += 1 - abs(upwardsDir.z());

		_rigidBody.applyCentralForce(upwardsDir * stickyForceScale * (GRAVITY_Z * UU_TO_BT) * CAR_MASS_BT);
	}
}

void Car::_UpdateBoost(float tickTime, const MutatorConfig& mutatorConfig, float forwardSpeed_UU) {
	using namespace RLConst;

	bool hasBoost = _internalState.boost > 0;

	if (hasBoost) { // Update boosting timer
		if (_internalState.isBoosting) {
			if (controls.boost || _internalState.boostingTime < BOOST_MIN_TIME) {
				// Keep boosting
				_internalState.isBoosting = true;
			} else {
				_internalState.isBoosting = false;
			}
		} else {
			if (controls.boost) {
				// Start boosting
				_internalState.isBoosting = controls.boost;
			}
		}
	} else {
		_internalState.isBoosting = false;
	}

	if (_internalState.isBoosting) {
		_internalState.boostingTime += tickTime;
	} else {
		_internalState.boostingTime = 0;
	}

	// Apply boosting force and consume boost
	if (_internalState.isBoosting) {
		_internalState.boost = RS_MAX(_internalState.boost - mutatorConfig.boostUsedPerSecond * tickTime, 0);
		_rigidBody.applyCentralForce(
			(_internalState.isOnGround ? mutatorConfig.boostAccelGround : mutatorConfig.boostAccelAir) * UU_TO_BT
			* GetForwardDir() * CAR_MASS_BT
		);
		_internalState.timeSinceBoosted = 0;
	} else {
		_internalState.timeSinceBoosted += tickTime;

		// Recharge boost
		if (mutatorConfig.rechargeBoostEnabled)
			if (_internalState.timeSinceBoosted >= mutatorConfig.rechargeBoostDelay)
				_internalState.boost += mutatorConfig.rechargeBoostPerSecond * tickTime;
	}

	_internalState.boost = RS_MIN(_internalState.boost, RLConst::BOOST_MAX);
}

void Car::_UpdateJump(float tickTime, const MutatorConfig& mutatorConfig, bool jumpPressed) {
	using namespace RLConst;
	if (_internalState.isOnGround && !_internalState.isJumping) {
		if (_internalState.hasJumped && _internalState.jumpTime < JUMP_MIN_TIME + JUMP_RESET_TIME_PAD) {
			// Don't reset the jump just yet, we might still be leaving the ground
			// This fixes the bug where jump is reset before we actually leave the ground after a minimum-time jump
			// TODO: RL does something similar to this time-pad, but not exactly the same
		} else {
			_internalState.hasJumped = false;
			_internalState.jumpTime = 0;
		}
	}

	if (_internalState.isJumping) {
		if (_internalState.jumpTime < JUMP_MIN_TIME || (controls.jump && _internalState.jumpTime < JUMP_MAX_TIME)) {
			// Continue jump
			_internalState.isJumping = true;
		} else {
			// We can't keep jumping any longer
			_internalState.isJumping = false;
		}
	} else if (_internalState.isOnGround && jumpPressed) {
		// Start jumping
		_internalState.isJumping = true;
		_internalState.jumpTime = 0;
		btVector3 jumpStartForce = GetUpDir() * mutatorConfig.jumpImmediateForce * UU_TO_BT * CAR_MASS_BT;
		_rigidBody.applyCentralImpulse(jumpStartForce);
	}

	if (_internalState.isJumping) {
		_internalState.hasJumped = true;

		// Apply extra long-jump force
		btVector3 totalJumpForce = GetUpDir() * mutatorConfig.jumpAccel;

		if (_internalState.jumpTime < JUMP_MIN_TIME) {
			// TODO: Either move to RLConst or preferably don't use this system at all
			constexpr float JUMP_PRE_MIN_ACCEL_SCALE = 0.62f;
			totalJumpForce *= JUMP_PRE_MIN_ACCEL_SCALE;
		}

		_rigidBody.applyCentralForce(totalJumpForce * UU_TO_BT * CAR_MASS_BT);
	}

	if (_internalState.isJumping || _internalState.hasJumped) {
		_internalState.jumpTime += tickTime;
	}
}

void Car::_UpdateAirTorque(float tickTime, const MutatorConfig& mutatorConfig, bool updateAirControl) {
	using namespace RLConst;

	btVector3
		dirPitch_right = -GetRightDir(),
		dirYaw_up = GetUpDir(),
		dirRoll_forward = -GetForwardDir();

	bool doAirControl = false;
	if (_internalState.isFlipping)
		_internalState.isFlipping = _internalState.hasFlipped && _internalState.flipTime < FLIP_TORQUE_TIME;

	if (_internalState.isFlipping) {

		btVector3 relDodgeTorque = _internalState.flipRelTorque;

		if (!_internalState.flipRelTorque.IsZero()) {
			// Flip cancel check
			float pitchScale = 1;
			if (relDodgeTorque.y() != 0 && controls.pitch != 0) {
				if (RS_SGN(relDodgeTorque.y()) == RS_SGN(controls.pitch)) {

#ifndef RS_MAX_SPEED
					pitchScale = 1 - RS_MIN(abs(controls.pitch), 1); // Sanity clamp
#else
					pitchScale = 1 - abs(controls.pitch); // No sanity check
#endif
					doAirControl = true;
				}
			}

			relDodgeTorque.y() *= pitchScale;

			btVector3 dodgeTorque = relDodgeTorque * btVector3(FLIP_TORQUE_X, FLIP_TORQUE_Y, 0);
			_rigidBody.applyTorque(_rigidBody.m_invInertiaTensorWorld.inverse() * _rigidBody.getWorldTransform().m_basis * dodgeTorque);
		} else {
			// Stall, allow air control
			doAirControl = true;
		}
	} else {
		doAirControl = true;
	}

	doAirControl &= !_internalState.isAutoFlipping;
	doAirControl &= updateAirControl;
	if (doAirControl) {

		float pitchTorqueScale = 1;

		btVector3 torque;
		if (controls.pitch || controls.yaw || controls.roll) {

			if (_internalState.isFlipping) {
				pitchTorqueScale = 0;
			} else if (_internalState.hasFlipped) {
				// Extra pitch lock after flip has finished
				if (_internalState.flipTime < FLIP_TORQUE_TIME + FLIP_PITCHLOCK_EXTRA_TIME)
					pitchTorqueScale = 0;
			}

			// TODO: Use actual dot product operator functions (?)
			torque = (controls.pitch * dirPitch_right * pitchTorqueScale * CAR_AIR_CONTROL_TORQUE.x) +
				(controls.yaw * dirYaw_up * CAR_AIR_CONTROL_TORQUE.y) +
				(controls.roll * dirRoll_forward * CAR_AIR_CONTROL_TORQUE.z);
		} else {
			torque = { 0, 0, 0 };
		}

		auto angVel = _rigidBody.m_angularVelocity;

		// TODO: Use actual dot product operator functions (?)
		float
			dampPitch = dirPitch_right.dot(angVel) * CAR_AIR_CONTROL_DAMPING.x * (1 - abs(doAirControl ? (controls.pitch * pitchTorqueScale) : 0)),
			dampYaw = dirYaw_up.dot(angVel) * CAR_AIR_CONTROL_DAMPING.y * (1 - abs(doAirControl ? controls.yaw : 0)),
			dampRoll = dirRoll_forward.dot(angVel) * CAR_AIR_CONTROL_DAMPING.z;

		btVector3 damping =
			(dirYaw_up * dampYaw) +
			(dirPitch_right * dampPitch) +
			(dirRoll_forward * dampRoll);
		_rigidBody.applyTorque(_rigidBody.m_invInertiaTensorWorld.inverse() * (torque - damping) * CAR_TORQUE_SCALE);
	}

	if (controls.throttle != 0)
		_rigidBody.applyCentralForce(GetForwardDir() * controls.throttle * THROTTLE_AIR_ACCEL * UU_TO_BT * CAR_MASS_BT);
}

void Car::_UpdateDoubleJumpOrFlip(float tickTime, const MutatorConfig& mutatorConfig, bool jumpPressed, float forwardSpeed_UU) {
	using namespace RLConst;

	float tickTimeScale = tickTime / (1 / 120.f);

	if (_internalState.isOnGround) {
		_internalState.hasDoubleJumped = false;
		_internalState.hasFlipped = false;
		_internalState.airTime = 0;
		_internalState.airTimeSinceJump = 0;
		_internalState.flipTime = 0;
	} else {
		_internalState.airTime += tickTime;

		if (_internalState.hasJumped && !_internalState.isJumping) {
			_internalState.airTimeSinceJump += tickTime;
		} else {
			_internalState.airTimeSinceJump = 0;
		}

		if (jumpPressed && _internalState.airTimeSinceJump < DOUBLEJUMP_MAX_DELAY) {
			float inputMagnitude = abs(controls.yaw) + abs(controls.pitch) + abs(controls.roll);
			bool isFlipInput = inputMagnitude >= config.dodgeDeadzone;

			bool canUse;

			if (isFlipInput) {
				canUse = (!_internalState.hasDoubleJumped && !_internalState.hasFlipped) || mutatorConfig.unlimitedFlips;
			} else {
				canUse = (!_internalState.hasDoubleJumped && !_internalState.hasFlipped) || mutatorConfig.unlimitedDoubleJumps;
			}

			if (_internalState.isAutoFlipping)
				canUse = false;

			if (canUse) {
				if (isFlipInput) {
					// Begin flipping
					_internalState.flipTime = 0;
					_internalState.hasFlipped = true;
					_internalState.isFlipping = true;

					// Apply initial dodge vel and set later dodge vel
					// Replicated based on https://github.com/samuelpmish/RLUtilities/blob/develop/src/simulation/car.cc
					{
						float forwardSpeedRatio = abs(forwardSpeed_UU) / CAR_MAX_SPEED;

						btVector3 dodgeDir = btVector3(-controls.pitch, controls.yaw + controls.roll, 0);

						if (abs(controls.yaw + controls.roll) < 0.1f && abs(controls.pitch) < 0.1f) {
							dodgeDir = { 0, 0, 0 };
						} else {
							dodgeDir = dodgeDir.safeNormalized();
						}

						_internalState.flipRelTorque = btVector3(-dodgeDir.y() / tickTimeScale, dodgeDir.x() / tickTimeScale, 0);

						if (abs(dodgeDir.x()) < 0.1f) dodgeDir.x() = 0;
						if (abs(dodgeDir.y()) < 0.1f) dodgeDir.y() = 0;

						if (!dodgeDir.fuzzyZero()) {
							bool shouldDodgeBackwards;

							if (abs(forwardSpeed_UU) < 100.0f) {
								shouldDodgeBackwards = dodgeDir.x() < 0.0f;
							} else {
								shouldDodgeBackwards = (dodgeDir.x() >= 0.0f) != (forwardSpeed_UU >= 0.0f);
							}

							Vec initalDodgeVel = dodgeDir * FLIP_INITIAL_VEL_SCALE;

							float maxSpeedScaleX =
								shouldDodgeBackwards ? FLIP_BACKWARD_IMPULSE_MAX_SPEED_SCALE : FLIP_FORWARD_IMPULSE_MAX_SPEED_SCALE;

							initalDodgeVel.x *= ((maxSpeedScaleX - 1) * forwardSpeedRatio) + 1.f;
							initalDodgeVel.y *= ((FLIP_SIDE_IMPULSE_MAX_SPEED_SCALE - 1) * forwardSpeedRatio) + 1.f;

							if (shouldDodgeBackwards)
								initalDodgeVel.x *= FLIP_BACKWARD_IMPULSE_SCALE_X;

							Vec forwardDir2D = GetForwardDir().To2D().Normalized();
							Vec rightDir2D = Vec(-forwardDir2D.y, forwardDir2D.x, 0.f);

							Vec finalDeltaVel = initalDodgeVel.x * forwardDir2D + initalDodgeVel.y * rightDir2D;

							_rigidBody.applyCentralImpulse(finalDeltaVel * UU_TO_BT * CAR_MASS_BT);
						}
					}

				} else {
					// Double jump, add upwards velocity
					btVector3 jumpStartForce = GetUpDir() * JUMP_IMMEDIATE_FORCE * UU_TO_BT * CAR_MASS_BT;
					_rigidBody.applyCentralImpulse(jumpStartForce);

					_internalState.hasDoubleJumped = true;
				}
			}
		}
	}

	if (_internalState.isFlipping) {
		_internalState.flipTime += tickTime;
		if (_internalState.flipTime <= FLIP_TORQUE_TIME) {
			if (_internalState.flipTime >= FLIP_Z_DAMP_START && (_rigidBody.m_linearVelocity.z() < 0 || _internalState.flipTime < FLIP_Z_DAMP_END)) {
				_rigidBody.m_linearVelocity.z() *= powf(1 - FLIP_Z_DAMP_120, tickTimeScale);
			}
		}
	} else if (_internalState.hasFlipped) {
		// Increment flip time even after we are done flipping
		// We need to count the time after for FLIP_PITCHLOCK_EXTRA_TIME to work
		_internalState.flipTime += tickTime;
	}
}

void Car::_UpdateAutoFlip(float tickTime, const MutatorConfig& mutatorConfig, bool jumpPressed) {
	using namespace RLConst;

	// TODO: Improve accuracy

	if (
		jumpPressed &&
		_internalState.worldContact.hasContact &&
		_internalState.worldContact.contactNormal.z > CAR_AUTOFLIP_NORMZ_THRESH
		) {

		// TODO: Slow :(
		Angle angles = Angle::FromRotMat(_internalState.rotMat);

		float absRoll = abs(angles.roll);
		if (absRoll > CAR_AUTOFLIP_ROLL_THRESH) {
			_internalState.autoFlipTimer = CAR_AUTOFLIP_TIME * (absRoll / M_PI);
			_internalState.autoFlipTorqueScale = (angles.roll > 0) ? 1 : -1;
			_internalState.isAutoFlipping = true;

			_rigidBody.applyCentralImpulse(-GetUpDir() * CAR_AUTOFLIP_IMPULSE * UU_TO_BT * CAR_MASS_BT);
		}
	}

	if (_internalState.isAutoFlipping) {
		if (_internalState.autoFlipTimer <= 0) {
			_internalState.isAutoFlipping = false;
			_internalState.autoFlipTimer = 0;
		} else {
			_rigidBody.m_angularVelocity += GetForwardDir() * CAR_AUTOFLIP_TORQUE * _internalState.autoFlipTorqueScale * tickTime;

			_internalState.autoFlipTimer -= tickTime;
		}
	}
}

void Car::_UpdateAutoRoll(float tickTime, const MutatorConfig& mutatorConfig, int numWheelsInContact) {
	using namespace RLConst;

	btVector3 groundUpDir;
	if (numWheelsInContact > 0) {
		groundUpDir = _bulletVehicle.getUpwardsDirFromWheelContacts();
	} else {
		groundUpDir = _internalState.worldContact.contactNormal;
	}

	btVector3 groundDownDir = -groundUpDir;

	btVector3
		forwardDir = GetForwardDir(),
		rightDir = GetRightDir(),
		upDir = GetUpDir();
	
	btVector3
		crossRightDir = groundUpDir.cross(forwardDir),
		crossForwardDir = groundDownDir.cross(crossRightDir);

	float
		rightTorqueFactor = 1 - RS_CLAMP(rightDir.dot(crossRightDir), 0, 1),
		forwardTorqueFactor = 1 - RS_CLAMP(forwardDir.dot(crossForwardDir), 0, 1);

	Vec
		torqueDirRight = forwardDir * (rightDir.dot(groundUpDir) >= 0 ? -1 : 1),
		torqueDirForward = rightDir * (forwardDir.dot(groundUpDir) >= 0 ? 1 : -1);

	Vec torqueRight = torqueDirRight * rightTorqueFactor;
	Vec torqueForward = torqueDirForward * forwardTorqueFactor;

	_rigidBody.applyCentralForce(groundDownDir * RLConst::CAR_AUTOROLL_FORCE * UU_TO_BT * CAR_MASS_BT);
	_rigidBody.applyTorque(_rigidBody.m_invInertiaTensorWorld.inverse() * (torqueForward + torqueRight) * RLConst::CAR_AUTOROLL_TORQUE);
}

// ---- PhysicsRevision::GAME_V1 ------------------------------------------------------------------
// Each function below follows one piece of the game's own code; the addresses are in
// RocketLeague.exe (++Prime+Update61-CL-537469) and docs/findings.md walks through them.

void Car::_UpdateDodgeGame(float tickTime, const MutatorConfig& mutatorConfig, bool jumpPressed, float forwardSpeed_UU) {
	using namespace RLConst;
	CarState& s = _internalState;

	// CarComponent_Dodge_TA::PrePhysicsStep (0x140eeb460): the dodge ends on landing,
	// or once its timer passes DodgeTorqueTime
	if (s.isFlipping && (s.isOnGround || s.flipTime > Game::DODGE_TORQUE_TIME)) {
		s.isFlipping = false;
		s.timeSinceFlipEnded = 0;
	}

	if (s.isOnGround) {
		s.hasDoubleJumped = false;
		s.hasFlipped = false;
		s.airTime = 0;
		s.airTimeSinceJump = 0;
		s.flipTime = 0;
	} else if (jumpPressed) {
		// Car_TA.OnJumpPressed: in the air, a second jump is allowed if the car never jumped,
		// or within MaxTimeForDodge of the jump (or the last dodge) ending (IsWithinDodgeTimeWindow)
		bool inWindow =
			!s.hasJumped || s.isJumping ||
			s.airTimeSinceJump <= DOUBLEJUMP_MAX_DELAY || s.timeSinceFlipEnded <= DOUBLEJUMP_MAX_DELAY;

		// Car_TA.HasDodgeInput: |DodgeForward| + |DodgeRight| + |Roll| >= DodgeInputThreshold
		float inputMagnitude = abs(controls.pitch) + abs(controls.yaw) + abs(controls.roll);
		bool isFlipInput = inputMagnitude >= config.dodgeDeadzone;

		bool canUse;
		if (isFlipInput) {
			canUse = (!s.hasDoubleJumped && !s.hasFlipped) || mutatorConfig.unlimitedFlips;
		} else {
			canUse = (!s.hasDoubleJumped && !s.hasFlipped) || mutatorConfig.unlimitedDoubleJumps;
		}

		if (s.isAutoFlipping)
			canUse = false;

		// An active dodge cannot be restarted (CarComponent_TA.SetActive ignores it)
		if (isFlipInput && s.isFlipping)
			canUse = false;

		if (inWindow && canUse) {
			if (isFlipInput) {
				// CarComponent_Dodge_TA.Active.SetDodgeSettings (UnrealScript):
				// DodgeDirection = Normal(DodgeForward, DodgeRight + Roll), from the unscaled stick
				Vec dir = GameSafeNormal(Vec(-controls.pitch, controls.yaw + controls.roll, 0));

				// Same layout as RocketSim: x is the roll part, y the pitch part
				s.flipRelTorque = Vec(-dir.y, dir.x, 0);
				s.flipTime = 0;
				s.hasFlipped = true;
				s.isFlipping = true;

				// CarComponent_Dodge_TA::ApplyForces at ActiveTime 0 (0x140e7d6c0)
				_ApplyDodgeImpulseGame(dir, forwardSpeed_UU);
			} else {
				// CarComponent_DoubleJump_TA: JumpImpulse 52500 / mass 180
				btVector3 jumpStartForce = GetUpDir() * JUMP_IMMEDIATE_FORCE * UU_TO_BT * CAR_MASS_BT;
				_rigidBody.applyCentralImpulse(jumpStartForce);
				s.hasDoubleJumped = true;
			}
		}
	}

	// The dodge torque is applied every tick it is active, starting the tick it begins
	if (s.isFlipping)
		_ApplyDodgeTorqueGame(s.flipTime);
}

void Car::_ApplyDodgeImpulseGame(const Vec& dir, float forwardSpeed_UU) {
	using namespace RLConst;

	// CarComponent_Dodge_TA::GetDodgeImpulse (0x140ebb090)
	float x = (abs(dir.x) > Game::DODGE_IMPULSE_MIN_COMPONENT) ? dir.x : 0;
	float y = (abs(dir.y) > Game::DODGE_IMPULSE_MIN_COMPONENT) ? dir.y : 0;
	if (x == 0 && y == 0)
		return;

	bool backwards;
	if (abs(forwardSpeed_UU) < Game::DODGE_BACKWARDS_MIN_SPEED) {
		backwards = x < 0;
	} else {
		backwards = (x >= 0) != (forwardSpeed_UU >= 0);
	}

	float speedRatio = abs(forwardSpeed_UU) / CAR_MAX_SPEED;

	float impulseX, maxScaleX;
	if (backwards) {
		impulseX = x * Game::DODGE_BACKWARD_IMPULSE;
		maxScaleX = Game::DODGE_BACKWARD_IMPULSE_MAX_SPEED_SCALE;
	} else {
		impulseX = x * Game::DODGE_FORWARD_IMPULSE;
		maxScaleX = Game::DODGE_FORWARD_IMPULSE_MAX_SPEED_SCALE;
	}
	float impulseY = y * Game::DODGE_SIDE_IMPULSE;

	impulseX = ((maxScaleX - 1) * speedRatio + 1) * impulseX;
	impulseY = ((Game::DODGE_SIDE_IMPULSE_MAX_SPEED_SCALE - 1) * speedRatio + 1) * impulseY;

	// The impulse is applied in the car's heading frame (yaw only)
	Vec forwardDir2D = GetForwardDir().To2D().Normalized();
	Vec rightDir2D = Vec(-forwardDir2D.y, forwardDir2D.x, 0.f);
	Vec impulse = forwardDir2D * impulseX + rightDir2D * impulseY; // mass * uu/s

	// CarComponent_Dodge_TA::ApplyDodgeImpulse (0x140e7bc40): an impulse, so heavier cars dodge less
	btVector3 impulseBT = impulse * UU_TO_BT;
	if (GameAnyAbove(impulseBT, 0))
		_rigidBody.applyCentralImpulse(impulseBT);
}

void Car::_ApplyDodgeTorqueGame(float activeTime) {
	using namespace RLConst;
	CarState& s = _internalState;

	// CarComponent_Dodge_TA.Active.SetDodgeSettings rounds the torque to whole numbers
	float torqueX = GameRound(Game::DODGE_SIDE_TORQUE * s.flipRelTorque.x);
	float torqueY = GameRound(Game::DODGE_FORWARD_TORQUE * s.flipRelTorque.y);

	// CarComponent_Dodge_TA::ApplyTorqueForces (0x140e80260)
	if (activeTime >= Game::DODGE_MIN_TORQUE_TIME) {
		// Flip cancel: the unscaled pitch stick against the flip scales its pitch torque down.
		// Input.DodgeForward is -pitch.
		float dodgeForward = -controls.pitch;
		float scale;
		if (torqueY < 0) {
			scale = 1 - RS_CLAMP(dodgeForward, 0.f, 1.f);
		} else {
			scale = 1 + RS_CLAMP(dodgeForward, -1.f, 0.f);
		}
		torqueY *= scale;
	}

	// Applied as an angular acceleration (force mode 5: multiplied by the inertia tensor)
	btVector3 torque = _rigidBody.getWorldTransform().m_basis * btVector3(torqueX, torqueY, 0);
	if (GameAnyAbove(torque, Game::FORCE_EPSILON))
		_rigidBody.applyTorque(_rigidBody.m_invInertiaTensorWorld.inverse() * torque);

	// Z damping: from DodgeZDampingDelay, while falling or for DodgeZDampingUpTime more
	if (activeTime >= Game::DODGE_Z_DAMPING_DELAY) {
		float vz = _rigidBody.m_linearVelocity.z();
		if (vz < 0 || activeTime < Game::DODGE_Z_DAMPING_DELAY + Game::DODGE_Z_DAMPING_UP_TIME)
			_rigidBody.m_linearVelocity.z() = vz + (-vz * Game::DODGE_Z_DAMPING);
	}
}

void Car::_UpdateAirControlGame(float tickTime, const MutatorConfig& mutatorConfig, float pitchInput) {
	using namespace RLConst;
	const CarState& s = _internalState;

	// CarComponent_AirControl_TA::ApplyForces (0x140e7c3e0). The aerial sensitivity scales the
	// stick here and nowhere else.
	float
		pitch = GameScaleInput(pitchInput, config.airControlSensitivity),
		yaw = GameScaleInput(controls.yaw, config.airControlSensitivity),
		roll = GameScaleInput(controls.roll, config.airControlSensitivity);

	// Pitch is locked while a dodge runs and for 0.3 s after it ends. Yaw, roll and the
	// damping keep working during a dodge.
	if (s.isFlipping || s.timeSinceFlipEnded < Game::AIR_PITCH_LOCK_TIME)
		pitch = 0;

	btVector3
		dirPitch_right = -GetRightDir(),
		dirYaw_up = GetUpDir(),
		dirRoll_forward = -GetForwardDir();

	btMatrix3x3 inertia = _rigidBody.m_invInertiaTensorWorld.inverse();

	btVector3 torque =
		(pitch * dirPitch_right * CAR_AIR_CONTROL_TORQUE.x) +
		(yaw * dirYaw_up * CAR_AIR_CONTROL_TORQUE.y) +
		(roll * dirRoll_forward * CAR_AIR_CONTROL_TORQUE.z);
	torque *= CAR_TORQUE_SCALE;
	if (GameAnyAbove(torque, Game::FORCE_EPSILON))
		_rigidBody.applyTorque(inertia * torque);

	btVector3 angVel = _rigidBody.m_angularVelocity;
	float
		dampPitch = dirPitch_right.dot(angVel) * CAR_AIR_CONTROL_DAMPING.x * (1 - abs(pitch)),
		dampYaw = dirYaw_up.dot(angVel) * CAR_AIR_CONTROL_DAMPING.y * (1 - abs(yaw)),
		dampRoll = dirRoll_forward.dot(angVel) * CAR_AIR_CONTROL_DAMPING.z;

	btVector3 damping =
		(dirYaw_up * dampYaw) +
		(dirPitch_right * dampPitch) +
		(dirRoll_forward * dampRoll);
	damping *= -CAR_TORQUE_SCALE;
	if (GameAnyAbove(damping, Game::FORCE_EPSILON))
		_rigidBody.applyTorque(inertia * damping);

	// Air throttle: full while the boost component is active (as of the previous tick, since
	// AirControl steps before Boost), otherwise the throttle input
	float throttle = s.isBoosting ? 1.f : controls.throttle;
	if (throttle != 0)
		_rigidBody.applyCentralForce(GetForwardDir() * throttle * THROTTLE_AIR_ACCEL * UU_TO_BT * CAR_MASS_BT);
}

void Car::_UpdateBoostGame(float tickTime, const MutatorConfig& mutatorConfig) {
	using namespace RLConst;
	CarState& s = _internalState;

	// CarComponent_Boost_TA::PrePhysicsStep (0x140eeb250)
	if (!s.isBoosting) {
		if (mutatorConfig.rechargeBoostEnabled && s.timeSinceBoosted >= mutatorConfig.rechargeBoostDelay)
			s.boost += mutatorConfig.rechargeBoostPerSecond * tickTime;

		if (controls.boost && s.boost > 0) {
			s.isBoosting = true;
			s.boostingTime = 0;
		}
	} else {
		// Consumption starts the tick after activation
		s.boost = RS_MAX(s.boost - mutatorConfig.boostUsedPerSecond * tickTime, 0);

		// CanDeactivate: empty, or released after MinBoostTime
		if (s.boost == 0 || (!controls.boost && s.boostingTime >= BOOST_MIN_TIME)) {
			s.isBoosting = false;
			s.boostingTime = 0;
		}
	}

	// CarComponent_Boost_TA::ApplyForces (0x140e7d5b0): one force on the ground and in the air.
	// The extra push in the air is the air control throttle above.
	if (s.isBoosting) {
		_rigidBody.applyCentralForce(mutatorConfig.boostAccelGround * UU_TO_BT * GetForwardDir() * CAR_MASS_BT);
		s.timeSinceBoosted = 0;
	} else {
		s.timeSinceBoosted += tickTime;
	}

	s.boost = RS_MIN(s.boost, BOOST_MAX);
}

void Car::_UpdateTimersGame(float tickTime) {
	using namespace RLConst;
	CarState& s = _internalState;

	// Every component's timer counts up after the forces are applied
	if (s.isBoosting)
		s.boostingTime += tickTime;

	if (s.isFlipping) {
		s.flipTime += tickTime;
	} else {
		if (s.hasFlipped)
			s.flipTime += tickTime;
		s.timeSinceFlipEnded = RS_MIN(s.timeSinceFlipEnded + tickTime, 1000.f);
	}

	if (!s.isOnGround) {
		s.airTime += tickTime;
		if (s.hasJumped && !s.isJumping) {
			s.airTimeSinceJump += tickTime;
		} else {
			s.airTimeSinceJump = 0;
		}
	}
}

RS_NS_END
