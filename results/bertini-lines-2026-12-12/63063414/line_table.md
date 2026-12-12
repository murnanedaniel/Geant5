cascade samples 14990, leaf without source line 8

## records: 6052 samples, 40.4% of the cascade

| leaf function | line | samples | share of cascade |
|---|---|---|---|
| `G4DynamicParticle::Get4Momentum` | include/G4DynamicParticle.icc:166 | 633 | 4.22% |
| `CLHEP::Hep3Vector::unit` | Vector/ThreeVector.icc:283 | 495 | 3.30% |
| `CLHEP::Hep3Vector::mag2` | Vector/ThreeVector.icc:121 | 292 | 1.95% |
| `CLHEP::Hep3Vector::operator[]` | Vector/ThreeVector.icc:21 | 257 | 1.71% |
| `G4InuclParticle::setMomentum` | src/G4InuclParticle.cc:78 | 224 | 1.49% |
| `CLHEP::Hep3Vector::operator*=` | Vector/ThreeVector.icc:223 | 221 | 1.47% |
| `CLHEP::Hep3Vector::operator-` | Vector/ThreeVector.icc:217 | 213 | 1.42% |
| `CLHEP::HepLorentzVector::setVectMag` | Vector/LorentzVector.icc:194 | 204 | 1.36% |
| `CLHEP::Hep3Vector::Hep3Vector` | Vector/ThreeVector.icc:103 | 183 | 1.22% |
| `G4InuclParticle::getMass` | include/G4InuclParticle.hh:107 | 156 | 1.04% |
| `CLHEP::HepLorentzVector::mag` | Vector/LorentzVector.icc:152 | 128 | 0.85% |
| `CLHEP::Hep3Vector::operator*=` | Vector/ThreeVector.icc:221 | 123 | 0.82% |
| `CLHEP::HepLorentzVector::operator+` | Vector/LorentzVector.icc:88 | 117 | 0.78% |
| `G4DynamicParticle::~G4DynamicParticle` | src/G4DynamicParticle.cc:199 | 117 | 0.78% |
| `CLHEP::HepLorentzVector::setT` | Vector/LorentzVector.icc:52 | 110 | 0.73% |
| `G4InuclElementaryParticle::type` | include/G4InuclElementaryParticle.hh:103 | 105 | 0.70% |
| `CLHEP::Hep3Vector::dot` | Vector/ThreeVector.icc:236 | 98 | 0.65% |
| `G4InuclParticle::G4InuclParticle` | include/G4InuclParticle.hh:83 | 96 | 0.64% |
| `CLHEP::Hep3Vector::Hep3Vector` | Vector/ThreeVector.icc:106 | 93 | 0.62% |
| `CLHEP::Hep3Vector::operator+=` | Vector/ThreeVector.icc:203 | 89 | 0.59% |
| `G4DynamicParticle::Get4Momentum` | include/G4DynamicParticle.icc:164 | 75 | 0.50% |
| `G4DynamicParticle::G4DynamicParticle` | src/G4DynamicParticle.cc:150 | 73 | 0.49% |
| `G4DynamicParticle::SetKineticEnergy` | include/G4DynamicParticle.icc:241 | 67 | 0.45% |
| `CLHEP::Hep3Vector::set` | Vector/ThreeVector.icc:38 | 63 | 0.42% |
| `G4DynamicParticle::G4DynamicParticle` | src/G4DynamicParticle.cc:156 | 62 | 0.41% |

| caller function | line | samples | share of cascade |
|---|---|---|---|
| `G4NucleiModel::generateNucleon` | src/G4NucleiModel.cc:667 | 545 | 3.64% |
| `G4LorentzConvertor::setBullet` | src/G4LorentzConvertor.cc:67 | 370 | 2.47% |
| `G4LorentzConvertor::fillKinematics` | src/G4LorentzConvertor.cc:115 | 329 | 2.19% |
| `G4ElementaryParticleCollider::generateSCMfinalState` | src/G4ElementaryParticleCollider.cc:410 | 318 | 2.12% |
| `G4NucleiModel::generateInteractionPartners` | src/G4NucleiModel.cc:722 | 313 | 2.09% |
| `decltype ` | bits/stl_construct.h:97 | 264 | 1.76% |
| `G4ElementaryParticleCollider::collide` | src/G4ElementaryParticleCollider.cc:247 | 263 | 1.75% |
| `G4InuclSpecialFunctions::generateWithRandomAngles` | src/G4InuclSpecialFunctions.cc:195 | 226 | 1.51% |
| `G4NucleiModel::boundaryTransition` | src/G4NucleiModel.cc:1209 | 206 | 1.37% |
| `G4LorentzConvertor::fillKinematics` | src/G4LorentzConvertor.cc:116 | 168 | 1.12% |
| `G4CollisionOutput::getTotalOutputMomentum` | src/G4CollisionOutput.cc:239 | 146 | 0.97% |
| `G4CascadeCheckBalance::collide` | src/G4CascadeCheckBalance.cc:96 | 145 | 0.97% |
| `G4NucleiModel::generateParticleFate` | src/G4NucleiModel.cc:899 | 122 | 0.81% |
| `void std::_Construct<G4InuclElementaryParticle, G4InuclElementaryParticle const&>` | bits/stl_construct.h:119 | 122 | 0.81% |
| `G4LorentzConvertor::toTheCenterOfMass` | src/G4LorentzConvertor.cc:81 | 115 | 0.77% |
| `G4LorentzConvertor::toTheCenterOfMass` | src/G4LorentzConvertor.cc:87 | 112 | 0.75% |
| `G4LorentzConvertor::toTheCenterOfMass` | src/G4LorentzConvertor.cc:86 | 83 | 0.55% |
| `std::pair<G4InuclElementaryParticle, double>::pair` | bits/stl_pair.h:198 | 82 | 0.55% |
| `G4LorentzConvertor::getKinEnergyInTheTRS` | src/G4LorentzConvertor.cc:162 | 78 | 0.52% |
| `G4NucleiModel::generateParticleFate` | src/G4NucleiModel.cc:1042 | 77 | 0.51% |
| `G4CascadeFinalStateAlgorithm::GenerateTwoBody` | src/G4CascadeFinalStateAlgorithm.cc:197 | 73 | 0.49% |
| `std::pair<G4InuclElementaryParticle, double>::~pair` | bits/stl_pair.h:187 | 73 | 0.49% |
| `G4CascadeFinalStateAlgorithm::GenerateTwoBody` | src/G4CascadeFinalStateAlgorithm.cc:189 | 68 | 0.45% |
| `void std::destroy_at<G4InuclElementaryParticle>` | bits/stl_construct.h:88 | 68 | 0.45% |
| `G4LorentzConvertor::fillKinematics` | src/G4LorentzConvertor.cc:118 | 62 | 0.41% |

## types: 1784 samples, 11.9% of the cascade

| leaf function | line | samples | share of cascade |
|---|---|---|---|
| `G4Proton::Definition` | src/G4Proton.cc:46 | 259 | 1.73% |
| `G4Proton::Definition` | src/G4Proton.cc:83 | 237 | 1.58% |
| `G4Neutron::Definition` | src/G4Neutron.cc:94 | 228 | 1.52% |
| `G4Neutron::Definition` | src/G4Neutron.cc:51 | 202 | 1.35% |
| `G4Proton::Definition` | src/G4Proton.cc:47 | 109 | 0.73% |
| `G4Neutron::Definition` | src/G4Neutron.cc:52 | 106 | 0.71% |
| `G4InuclElementaryParticle::type` | include/G4InuclElementaryParticle.hh:103 | 105 | 0.70% |
| `G4InuclElementaryParticle::type` | src/G4InuclElementaryParticle.cc:170 | 59 | 0.39% |
| `G4InuclElementaryParticle::makeDefinition` | src/G4InuclElementaryParticle.cc:58 | 42 | 0.28% |
| `G4InuclElementaryParticle::type` | src/G4InuclElementaryParticle.cc:117 | 35 | 0.23% |
| `G4InuclElementaryParticle::makeDefinition` | src/G4InuclElementaryParticle.cc:111 | 32 | 0.21% |
| `G4InuclElementaryParticle::type` | src/G4InuclElementaryParticle.cc:116 | 31 | 0.21% |
| `G4InuclElementaryParticle::type` | src/G4InuclElementaryParticle.cc:115 | 21 | 0.14% |
| `G4NucleiProperties::GetNuclearMass` | src/G4NucleiProperties.cc:143 | 20 | 0.13% |
| `G4PionPlus::Definition` | src/G4PionPlus.cc:47 | 19 | 0.13% |
| `G4InuclElementaryParticle::makeDefinition` | src/G4InuclElementaryParticle.cc:57 | 19 | 0.13% |
| `G4NucleiProperties::GetNuclearMass` | src/G4NucleiProperties.cc:66 | 15 | 0.10% |
| `G4InuclElementaryParticle::type` | src/G4InuclElementaryParticle.cc:118 | 14 | 0.09% |
| `G4PionMinus::Definition` | src/G4PionMinus.cc:86 | 13 | 0.09% |
| `G4PionPlus::Definition` | src/G4PionPlus.cc:86 | 13 | 0.09% |
| `G4Electron::Definition` | src/G4Electron.cc:47 | 12 | 0.08% |
| `G4ParticleDefinition::GetPDGSpin` | include/G4ParticleDefinition.hh:102 | 11 | 0.07% |
| `G4PionZero::Definition` | src/G4PionZero.cc:95 | 11 | 0.07% |
| `G4NucleiProperties::GetNuclearMass` | src/G4NucleiProperties.cc:88 | 10 | 0.07% |
| `G4ParticleDefinition::GetPDGCharge` | include/G4ParticleDefinition.hh:100 | 9 | 0.06% |

| caller function | line | samples | share of cascade |
|---|---|---|---|
| `G4NucleiModel::inverseMeanFreePath` | src/G4NucleiModel.cc:1902 | 165 | 1.10% |
| `G4CollisionOutput::getTotalStrangeness` | src/G4CollisionOutput.cc:297 | 155 | 1.03% |
| `G4CascadeCheckBalance::collide` | src/G4CascadeCheckBalance.cc:118 | 117 | 0.78% |
| `G4NucleiModel::inverseMeanFreePath` | src/G4NucleiModel.cc:1901 | 110 | 0.73% |
| `G4NucleiModel::inverseMeanFreePath` | src/G4NucleiModel.cc:1909 | 99 | 0.66% |
| `G4NucleiModel::generateInteractionPartners` | src/G4NucleiModel.cc:705 | 69 | 0.46% |
| `G4ElementaryParticleCollider::collide` | src/G4ElementaryParticleCollider.cc:179 | 67 | 0.45% |
| `G4CascadeFinalStateAlgorithm::Configure` | src/G4CascadeFinalStateAlgorithm.cc:99 | 65 | 0.43% |
| `G4InteractionCase::set` | src/G4InteractionCase.cc:68 | 53 | 0.35% |
| `G4ElementaryParticleCollider::generateSCMfinalState` | src/G4ElementaryParticleCollider.cc:410 | 48 | 0.32% |
| `G4NucleiModel::passFermi` | src/G4NucleiModel.cc:1083 | 45 | 0.30% |
| `G4NucleiModel::generateInteractionPartners` | src/G4NucleiModel.cc:776 | 44 | 0.29% |
| `G4CascadeCoalescence::clusterType` | src/G4CascadeCoalescence.cc:251 | 44 | 0.29% |
| `G4ElementaryParticleCollider::collide` | src/G4ElementaryParticleCollider.cc:217 | 42 | 0.28% |
| `G4NucleiModel::boundaryTransition` | src/G4NucleiModel.cc:1134 | 38 | 0.25% |
| `G4NucleiModel::passFermi` | src/G4NucleiModel.cc:1081 | 38 | 0.25% |
| `G4CascadeRecoilMaker::deltaM` | src/G4CascadeRecoilMaker.cc:201 | 37 | 0.25% |
| `G4NucleiModel::generateNucleon` | src/G4NucleiModel.cc:667 | 37 | 0.25% |
| `G4NucleiModel::forceFirst` | src/G4NucleiModel.cc:1345 | 36 | 0.24% |
| `G4IntraNucleiCascader::particleCanInteract` | src/G4IntraNucleiCascader.cc:932 | 36 | 0.24% |
| `G4CascadeFinalStateAlgorithm::SaveKinematics` | src/G4CascadeFinalStateAlgorithm.cc:119 | 34 | 0.23% |
| `G4ElementaryParticleCollider::collide` | src/G4ElementaryParticleCollider.cc:191 | 32 | 0.21% |
| `G4ElementaryParticleCollider::fillOutgoingMasses` | src/G4ElementaryParticleCollider.cc:432 | 31 | 0.21% |
| `G4NucleiModel::generateNucleonMomentum` | src/G4NucleiModel.cc:654 | 30 | 0.20% |
| `G4ElementaryParticleCollider::generateSCMfinalState` | src/G4ElementaryParticleCollider.cc:365 | 29 | 0.19% |
