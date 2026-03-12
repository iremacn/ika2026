/**
 * @file sliding_obstacle_plugin.cpp
 * @brief Gazebo Classic model plugin — kayar engel (sliding obstacle)
 *
 * Model'i belirtilen eksen boyunca ileri-geri hareket ettirir.
 *
 * SDF parametreleri:
 *   <distance>  Toplam hareket mesafesi (metre)   [varsayılan: 3.0]
 *   <speed>     Hız (m/s)                         [varsayılan: 0.2]
 *   <axis>      Hareket ekseni: x | y | z         [varsayılan: x]
 */

#include <gazebo/gazebo.hh>
#include <gazebo/physics/physics.hh>
#include <gazebo/common/common.hh>
#include <cmath>

namespace gazebo
{
  class SlidingObstaclePlugin : public ModelPlugin
  {
  public:
    void Load(physics::ModelPtr model, sdf::ElementPtr sdf) override
    {
      model_ = model;

      // ── Başlangıç pozisyonunu kaydet ──
      initial_pose_ = model_->WorldPose();

      // ── SDF parametrelerini oku ──
      distance_ = sdf->Get<double>("distance", 3.0).first;
      speed_    = sdf->Get<double>("speed",    0.2).first;

      std::string axis_str = sdf->Get<std::string>("axis", "x").first;
      if (axis_str == "y")
        axis_ = 1;
      else if (axis_str == "z")
        axis_ = 2;
      else
        axis_ = 0;  // x (varsayılan)

      // ── Periyot hesapla ──
      // Tam döngü (ileri + geri) = 2 * distance / speed
      period_ = 2.0 * distance_ / speed_;

      gzmsg << "[SlidingObstacle] distance=" << distance_
            << " m, speed=" << speed_
            << " m/s, axis=" << axis_str
            << ", period=" << period_ << " s\n";

      // ── Update callback'i bağla ──
      update_connection_ = event::Events::ConnectWorldUpdateBegin(
          std::bind(&SlidingObstaclePlugin::OnUpdate, this));
    }

  private:
    void OnUpdate()
    {
      // Geçen süre
      double t = model_->GetWorld()->SimTime().Double();

      // Triangle wave: 0 → distance → 0 → distance → ...
      //   frac = t / period  (kesirli döngü sayısı)
      //   saw  = |2 * frac(frac) - 1|   → 0→1→0 tekrarı
      //   offset = distance * (1 - saw)  → 0→distance→0 tekrarı
      double frac = t / period_;
      frac = frac - std::floor(frac);           // [0, 1)
      double saw  = std::abs(2.0 * frac - 1.0); // V şekli [1→0→1]
      double offset = distance_ * (1.0 - saw);  // [0→distance→0]

      // Yeni pozisyon
      ignition::math::Pose3d pose = initial_pose_;
      if (axis_ == 0)
        pose.Pos().X(initial_pose_.Pos().X() + offset);
      else if (axis_ == 1)
        pose.Pos().Y(initial_pose_.Pos().Y() + offset);
      else
        pose.Pos().Z(initial_pose_.Pos().Z() + offset);

      model_->SetWorldPose(pose);
    }

    physics::ModelPtr model_;
    event::ConnectionPtr update_connection_;

    ignition::math::Pose3d initial_pose_;
    double distance_ = 3.0;
    double speed_    = 0.2;
    double period_   = 30.0;
    int    axis_     = 0;
  };

  GZ_REGISTER_MODEL_PLUGIN(SlidingObstaclePlugin)
}
