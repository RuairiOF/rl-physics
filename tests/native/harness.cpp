// Scenario runner: reads a scenario on stdin, prints per-tick car state as CSV.
// Format:
//   preset <0-5>          car preset (octane dominus plank breakout hybrid merc)
//   ground <0|1>          flat static plane at z=0
//   carpos x y z | carvel x y z | carang x y z | carrot yaw pitch roll (radians) | boost b | onground 0/1
//   revision <0|1>        0 = upstream RocketSim rules, 1 = GAME_V1 (default 1)
//   dodgedz d | airsens s | steersens s   player settings
//   ticks N  then N lines: throttle steer pitch yaw roll jump boost handbrake
#include "RocketSim.h"
#include "../../core/libsrc/bullet3-3.24/BulletCollision/CollisionShapes/btStaticPlaneShape.h"
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using namespace RocketSim;

int main(int argc, char** argv) {
	RocketSim::InitFromMem({}, true);
	int preset = 0, ground = 1, revision = 1;
	float dodgeDZ = 0.5f, airSens = 1.f, steerSens = 1.f;
	CarState cs;
	cs.pos = Vec(0, 0, 17.01f);
	bool haveTicks = false;
	std::vector<CarControls> ctrls;
	std::string line;
	while (std::getline(std::cin, line)) {
		std::istringstream ss(line);
		std::string k; ss >> k;
		if (k.empty() || k[0] == '#') continue;
		if (k == "preset") ss >> preset;
		else if (k == "ground") ss >> ground;
		else if (k == "revision") ss >> revision;
		else if (k == "dodgedz") ss >> dodgeDZ;
		else if (k == "airsens") ss >> airSens;
		else if (k == "steersens") ss >> steerSens;
		else if (k == "carpos") ss >> cs.pos.x >> cs.pos.y >> cs.pos.z;
		else if (k == "carvel") ss >> cs.vel.x >> cs.vel.y >> cs.vel.z;
		else if (k == "carang") ss >> cs.angVel.x >> cs.angVel.y >> cs.angVel.z;
		else if (k == "carrot") { float y, p, r; ss >> y >> p >> r; cs.rotMat = Angle(y, p, r).ToRotMat(); }
		else if (k == "boost") ss >> cs.boost;
		else if (k == "onground") { int g; ss >> g; cs.isOnGround = g; }
		else if (k == "ticks") {
			int n; ss >> n;
			for (int i = 0; i < n && std::getline(std::cin, line); i++) {
				std::istringstream t(line);
				CarControls c; int j, b, h;
				t >> c.throttle >> c.steer >> c.pitch >> c.yaw >> c.roll >> j >> b >> h;
				c.jump = j; c.boost = b; c.handbrake = h;
#ifndef UPSTREAM
				int safety = 0;
				if (t >> safety) c.airPitchSafety = safety;
#endif
				ctrls.push_back(c);
			}
			haveTicks = true;
		}
	}
	const CarConfig* cfgs[6] = { &CAR_CONFIG_OCTANE, &CAR_CONFIG_DOMINUS, &CAR_CONFIG_PLANK, &CAR_CONFIG_BREAKOUT, &CAR_CONFIG_HYBRID, &CAR_CONFIG_MERC };
	ArenaConfig acfg = {};
	acfg.useCustomBroadphase = false;
	Arena* arena = Arena::Create(GameMode::THE_VOID, acfg, 120);
#ifndef UPSTREAM
	arena->SetMutatorConfig(MutatorConfig(GameMode::THE_VOID, (PhysicsRevision)revision));
#endif
	arena->_bulletWorld.removeCollisionObject(&arena->ball->_rigidBody);
	if (ground) {
		auto* plane = new btStaticPlaneShape(btVector3(0, 0, 1), 0);
		btRigidBody* rb = arena->_AddStaticCollisionShape(plane);
		rb->setRestitution(RLConst::ARENA_COLLISION_BASE_RESTITUTION);
		rb->setFriction(RLConst::ARENA_COLLISION_BASE_FRICTION);
		rb->setRollingFriction(0.f);
	}
	CarConfig cc = *cfgs[preset];
	cc.dodgeDeadzone = dodgeDZ;
#ifndef UPSTREAM
	cc.airControlSensitivity = airSens;
	cc.steeringSensitivity = steerSens;
#endif
	Car* car = arena->AddCar(Team::BLUE, cc);
	car->SetState(cs);
	std::cout << "tick,x,y,z,vx,vy,vz,wx,wy,wz,fx,fy,fz,ux,uy,uz,onGround,hasJumped,isJumping,hasDoubleJumped,hasFlipped,isFlipping,boost,wheels\n";
	for (size_t i = 0; i <= ctrls.size(); i++) {
		CarState s = car->GetState();
		int wheels = s.wheelsWithContact[0] + s.wheelsWithContact[1] + s.wheelsWithContact[2] + s.wheelsWithContact[3];
		printf("%zu,%.5f,%.5f,%.5f,%.5f,%.5f,%.5f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%d,%d,%d,%d,%d,%d,%.4f,%d\n", i,
			s.pos.x, s.pos.y, s.pos.z, s.vel.x, s.vel.y, s.vel.z, s.angVel.x, s.angVel.y, s.angVel.z,
			s.rotMat.forward.x, s.rotMat.forward.y, s.rotMat.forward.z, s.rotMat.up.x, s.rotMat.up.y, s.rotMat.up.z,
			s.isOnGround, s.hasJumped, s.isJumping, s.hasDoubleJumped, s.hasFlipped, s.isFlipping, s.boost, wheels);
		if (i == ctrls.size()) break;
		car->controls = ctrls[i];
		arena->Step(1);
	}
	return 0;
}
